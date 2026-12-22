// Independent reference for the six fixed examples only. No arbitrary user inputs.
// Integer arithmetic from USDA nutrient values and whole-gram portions.
// Optional: node qa/reference.js. The engine itself does not use Node.
function checkMenu(cat,req){
 if(!Array.isArray(req.profile.allergies))return {status:'INVALID_INPUT',plans:[]}
 const keys=['kcal','protein_g','carbs_g','fat_g'], slots=['breakfast','lunch','dinner'], change=req.replace, profile=req.profile, diets=['vegan','vegetarian','omnivore'], allergies=profile.allergies.map(x=>x=='groundnut'?'peanut':x)
 const screened={},exclusions={},pool=slots.map(()=>[])
 const eligible=[]
 for(let [id,m] of Object.entries(cat.meals)){
 let fail=[],num=keys.map(()=>0)
 for(let [iid,g] of Object.entries(m.grams)){
 const food=cat.ingredients[iid]
 if(!food?.checked||!food.source_id||!food.evidence_id){fail.push(iid+':UNCHECKED');continue}
 if(diets.indexOf(food.diet)>diets.indexOf(profile.diet))fail.push(iid+':DIET_CONFLICT_OR_UNKNOWN')
 for(let a of allergies){let v=food.allergens[a];if(v!='absent')fail.push(iid+':'+(v||'unknown').toUpperCase()+':'+a)}
 keys.forEach((k,j)=>num[j]+=g*Math.round(food.per_100g[k]*1000))
 }
 if(fail.length){exclusions[id]=fail;continue}
 let tags=new Set([...m.tags,id,...Object.keys(m.grams)])
 let matches=profile.preferences.filter(x=>tags.has(x))
 let points=4*Math.min(matches.length,2)-(profile.recent.includes(id)?3:0)
 if(change&&change.slot===m.slot){
 let old=cat.meals[change.current[m.slot]]
 if(change.feedback==='disliked'&&Object.keys(m.grams).some(k=>old.grams[k]&&!['oil','veg'].includes(k)))points-=2
 if(change.feedback==='repeat'&&m.group===old.group)points-=3
 }
 screened[id]={num,points,matches}
 eligible.push(id)
 if(!change || (change.slot===m.slot?id!==change.current[m.slot]:id===change.current[m.slot]))pool[slots.indexOf(m.slot)].push(id)
 }
 const plans=[],failed={},days=[]
 let examined=0
 for(const a of pool[0])for(const b of pool[1])for(const c of pool[2]){
 let ids=[a,b,c];examined++
 let daily_totals=Object.fromEntries(keys.map((k,i)=>[k,ids.reduce((n,id)=>n+screened[id].num[i],0)/100000]))
 let bad=false
 for(let [k,lim] of Object.entries(req.daily_bounds)){
 let issue=daily_totals[k]<lim.min?'below_min':daily_totals[k]>lim.max?'above_max':null
 if(issue){let key=k+':'+issue;failed[key]=(failed[key]||0)+1;bad=true}
 }
 if(bad)continue
 let meal_points=ids.reduce((a,x)=>a+screened[x].points,0),variety_bonus=2*(new Set(ids.map(k=>cat.meals[k].group)).size-1)
 days.push({meals:{breakfast:a,lunch:b,dinner:c},daily_totals,score:{meal_points,variety_bonus,total:meal_points+variety_bonus}})
 }
 days.sort((a,b)=>b.score.total-a.score.total||(Object.values(a.meals).join('!')<Object.values(b.meals).join('!')?-1:1))
 return {status:days.length?'CANDIDATE_GENERATED':'NO_ELIGIBLE_OPTION',plans:days.slice(0,req.top_k),exclusions,audit:{examined,feasible:days.length,failed_bounds:failed},eligible,screened}
}

function run(read) {
 const cat=read('aiml/data/catalogue.json')
 const checks=[]
 function check(ok,name){if(!ok)throw Error(name);checks.push(name)}
 const ids=Object.keys(cat.meals)
 check(ids.length===17 && Object.keys(cat.ingredients).length===19,'fixture inventory')
 for(let [id,m] of Object.entries(cat.meals)){
  check(m.composition_checked && Object.keys(m.grams).length>0 && Object.entries(m.grams).every(([k,g])=>cat.ingredients[k] && Number.isInteger(g)&&g>0),id+' composition')
 }
 for(let [id,m] of Object.entries(cat.ingredients)){
  check(m.checked && m.source_id && m.evidence_id && Object.values(m.per_100g).every(v=>Number.isFinite(v)&&v>=0),id+' reference units')
 }
 let baseline
 for(let name of ['baseline','returning','replacement','allergy','impossible','invalid']){
  const req=read('examples/'+name+'.json'), o=checkMenu(cat,req)
  if(name==='baseline')baseline=o
  const e=read('examples/'+name+'.expected.json')
  check(o.status===e.status && o.plans.length===e.plans.length,name+' status and count')
  if(name==='invalid')continue
  o.plans.forEach((p,i)=>{for(const key of ['kcal','protein_g','carbs_g','fat_g']) check(p.daily_totals[key]===e.plans[i].daily_totals[key],name+' '+key)})
  check(Object.keys(o.exclusions).length+o.eligible.length===ids.length,name+' full screening')
  for(let d of o.plans){
   const ms=Object.values(d.meals)
   check(ms.every(k=>!o.exclusions[k]),name+' no exclusions')
   for(let k of ms)for(let ingredient of Object.keys(cat.meals[k].grams)){
    let food=cat.ingredients[ingredient]
    check(req.profile.allergies.every(a=>food.allergens[a]==='absent')&&food.diet!=='omnivore'&&(req.profile.diet!=='vegan'||food.diet==='vegan'),name+' ingredient '+ingredient)
   }
   check(Object.entries(req.daily_bounds).every(([k,b])=>d.daily_totals[k]>=(b.min??0)&&d.daily_totals[k]<=(b.max??Infinity)),name+' daily constraints')
   if(name==='replacement')check(d.meals.breakfast==='oat_bowl'&&d.meals.lunch!=='dal_rice'&&d.meals.dinner==='millet_dal','replacement invariants')
  }
 }
 check(baseline.audit.examined===150 && baseline.audit.feasible===76,'baseline counts')
 check(baseline.plans[0].daily_totals.kcal===1740.7 && baseline.plans[0].daily_totals.protein_g===66.933,'baseline manual cross-check')
 check(Object.keys(checkMenu(cat,read('examples/allergy.json')).exclusions).length===17,'known exclusion set')
 check(checkMenu(cat,read('examples/impossible.json')).audit.failed_bounds['kcal:above_max']===150,'infeasible set')
 return checks.length+' fixture assertions passed in JavaScript. Python test results are separate.'
}
if(typeof require!=='undefined')console.log(run(path=>JSON.parse(require('fs').readFileSync(path,'utf8'))))
