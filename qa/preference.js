// Independent Beta(1,1) priors for a single synthetic profile.
function learn(result, events) {
  if (result.synthetic !== true || result.review_required !== true ||
      result.status !== "CANDIDATE_GENERATED") return [];
  const counts = new Map();
  for (const plan of result.plans)
    for (const id of Object.values(plan.meals)) counts.set(id, [1, 1]);
  for (const [id, liked] of events) {
    if (!counts.has(id) || typeof liked !== "boolean") throw Error("Invalid observation");
    counts.get(id)[liked ? 0 : 1]++;
  }
  return result.plans.map((plan, index) => {
    const estimates = Object.values(plan.meals).map(id => {
      const [yes, no] = counts.get(id);
      return {id, yes: yes-1, no: no-1, mean: yes/(yes+no)};
    });
    const adjustment = estimates.reduce((sum, item) => sum + 6*(item.mean-0.5), 0);
    return {plan, index, estimates, adjustment, score: plan.score.total + adjustment};
  }).sort((a,b) => b.score-a.score || a.index-b.index);
}
