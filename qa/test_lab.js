const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const html = fs.readFileSync(process.argv[2] || "Preference_Lab.html", "utf8");
const script = html.split("<script>")[1].split("</script>")[0];
new vm.Script(script);
const {learn, results} = vm.runInNewContext(script.split("const el =")[0]+"({learn, results})");
for (const result of Object.values(results)) {
  const before = JSON.stringify(result);
  const rows = learn(result, []);
  assert.equal(rows.length, result.plans.length);
  rows.forEach((row,i) => {
    assert.equal(row.plan, result.plans[i]);
    assert.equal(row.adjustment, 0);
    for (const {id} of row.estimates) {
      for (const liked of [true,false]) {
        const updated = learn(result, [[id,liked]]);
        assert.deepEqual(new Set(updated.map(r=>r.plan)), new Set(result.plans));
        const match = updated.find(r=>r.plan===row.plan);
        assert.equal(match.estimates.find(e=>e.id===id).mean, liked?2/3:1/3);
      }
    }
  });
  assert.equal(JSON.stringify(result),before);
}
assert.equal(learn(results.baseline,[["spiced_dal",true]])[0].index,1);
assert.throws(()=>learn(results.baseline,[["unknown",true]]));
assert.throws(()=>learn(results.baseline,[["spiced_dal","false"]]));
assert.equal(learn({...results.baseline,review_required:false},[]).length,0);
console.log("Preference lab checks passed");
