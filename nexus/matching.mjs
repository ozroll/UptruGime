// Match explicit buyer requirements against opted-in supplier capabilities.
const normalize = value => String(value ?? '').trim().toLowerCase();
const tags = values => new Set((Array.isArray(values) ? values : []).map(normalize).filter(Boolean));
export function matchBusinesses(buyer, suppliers) {
  const needs = tags(buyer.needs);
  if (!needs.size || !buyer.id) return [];
  return suppliers.flatMap(supplier => {
    if (!supplier.id || supplier.id === buyer.id || supplier.matchingConsent !== true || supplier.verified !== true) return [];
    const offers = tags(supplier.offers);
    const matched = [...needs].filter(need => offers.has(need));
    if (!matched.length) return [];
    const local = !!normalize(buyer.region) && normalize(buyer.region) === normalize(supplier.region);
    const remote = supplier.remote === true;
    if (!local && !remote) return [];
    const score = Math.round(80 * matched.length / needs.size + (local ? 20 : 10));
    return [{supplierId:supplier.id, score, matched, reason:local?'Same region':'Remote service available'}];
  }).sort((a,b)=>b.score-a.score || String(a.supplierId).localeCompare(String(b.supplierId)));
}
