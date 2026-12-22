// Dates in words, in the reader's own time zone.

const DAY = 86_400_000;
const midnight = (date) => new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();

/** "today", "yesterday" or "5 days ago". */
export function daysAgo(iso, now) {
  const days = Math.round((midnight(now) - midnight(new Date(iso))) / DAY);
  if (days <= 0) return "today";
  return days === 1 ? "yesterday" : `${days} days ago`;
}

export function dayAndTime(iso, now) {
  const time = new Date(iso).toLocaleTimeString("en-CA", { hour: "numeric", minute: "2-digit" });
  return `${daysAgo(iso, now)} at ${time}`;
}

export const postedOrAdded = (listing, now) =>
  listing.posted_at
    ? `Posted ${daysAgo(listing.posted_at, now)}`
    : `Added ${daysAgo(listing.added_at, now)}`;

export const daysLeft = (count) => (count <= 1 ? "Last day here" : `${count} days left`);
