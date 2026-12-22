// Search and filter listings. Plain functions, so they are easy to test.

const PROVINCES = [
  ["Alberta", "AB"],
  ["British Columbia", "BC"],
  ["Manitoba", "MB"],
  ["New Brunswick", "NB"],
  ["Newfoundland and Labrador", "NL"],
  ["Northwest Territories", "NT"],
  ["Nova Scotia", "NS"],
  ["Nunavut", "NU"],
  ["Ontario", "ON"],
  ["Prince Edward Island", "PE"],
  ["Quebec", "QC"],
  ["Saskatchewan", "SK"],
  ["Yukon", "YT"],
].map(([name, code]) => ({
  name,
  // A code counts only as capitals after a comma: "Toronto, ON", not "on-site".
  code: new RegExp(`,\\s*${code}\\b`),
  // "Quebec City" is found by its comma part, so a bare name must stand alone.
  word: new RegExp(`(^|[^a-z])${name}([^a-z]|$)`, "i"),
}));
const REMOTE = "Remote";
const ELSEWHERE = "Elsewhere in Canada";
const PLACES = [REMOTE, ...PROVINCES.map(({ name }) => name), ELSEWHERE];

export const SOURCES = {
  simplify: "SimplifyJobs",
  canadian: "Canadian tech internships",
  boards: "Job boards",
  pasted: "Pasted by you",
};

const plain = (text) => text.normalize("NFD").replace(/\p{Diacritic}/gu, "");
const fold = (text) => plain(text).toLowerCase();

/** The provinces a listing names, and "Remote". */
export function placesOf(listing) {
  const found = new Set();
  for (const location of listing.locations) {
    const text = plain(location);
    const here = PROVINCES.filter(({ code, word }) => code.test(text) || word.test(text));
    const remote = /\bremote\b/i.test(text);
    if (remote) found.add(REMOTE);
    here.forEach(({ name }) => found.add(name));
    if (!remote && here.length === 0) found.add(ELSEWHERE);
  }
  return found;
}

/** Places that at least one listing has, in a fixed order. */
export function placesIn(listings) {
  const found = new Set(listings.flatMap((listing) => [...placesOf(listing)]));
  return PLACES.filter((place) => found.has(place));
}

const newest = (listing) => Date.parse(listing.posted_at ?? listing.added_at);
const DAY = 24 * 60 * 60 * 1000;

/** Posted (or, without a posting date, added) in the last two days. */
export const isNew = (listing, now) => now - newest(listing) < 2 * DAY;

export const ORDERS = { newest: "Newest first", ending: "Ending soon" };

export function filterListings(
  listings,
  { query = "", place = "", source = "", found = false, within = 0, order = "newest" },
  now = new Date(),
) {
  const words = fold(query).split(/\s+/).filter(Boolean);
  const byNewest = (a, b) => newest(b) - newest(a) || b.id - a.id;
  const byEnding = (a, b) => a.days_left - b.days_left || byNewest(a, b);
  return listings
    .filter((listing) => {
      const text = fold([listing.title, listing.company, ...listing.locations].join(" "));
      return (
        words.every((word) => text.includes(word)) &&
        (!place || placesOf(listing).has(place)) &&
        (!source || listing.source === source) &&
        (!found || listing.contact_count > 0) &&
        (!within || now - newest(listing) < within * DAY)
      );
    })
    .sort(order === "ending" ? byEnding : byNewest);
}
