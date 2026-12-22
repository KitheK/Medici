/** Client-side match heuristics for ranking colours (no model call). */

export function matchScore(listing) {
  let score = 42;
  const contacts = listing.contact_count ?? 0;
  if (contacts >= 3) score += 28;
  else score += contacts * 8;
  if ((listing.days_left ?? 0) > 10) score += 8;
  if (listing.source === "simplify") score += 4;
  return Math.max(18, Math.min(94, score));
}

export function fitAdvice(score) {
  if (score >= 75) {
    return { level: "strong", label: "Strong Apply", hint: "Contacts and timing look favourable." };
  }
  if (score >= 55) {
    return { level: "worth", label: "Worth Applying", hint: "Reasonable fit; worth a tailored pass." };
  }
  return { level: "stretch", label: "Likely Skip", hint: "Treat as a stretch unless you strongly want this team." };
}

export function breakdownRows(listing) {
  const contacts = listing.contact_count ?? 0;
  const timing = Math.min(100, (listing.days_left ?? 0) * 8);
  const clarity = listing.url ? 72 : 48;
  return [
    { label: "Contacts found", value: Math.min(100, contacts * 33), level: contacts >= 2 ? "strong" : "worth" },
    { label: "Time on board", value: timing, level: (listing.days_left ?? 0) > 7 ? "worth" : "stretch" },
    { label: "Posting detail", value: clarity, level: clarity >= 70 ? "worth" : "stretch" },
  ];
}