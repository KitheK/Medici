// Which skills a posting names, and which of them are in your profile. Only words found in both
// places count: this is a tally to read, not a prediction of anything.

// Skills that postings for software, data and hardware internships commonly name.
const KNOWN = [
  "Python", "Java", "JavaScript", "TypeScript", "C", "C++", "C#", "Go", "Rust", "Kotlin", "Swift",
  "Ruby", "PHP", "Scala", "R", "MATLAB", "SQL", "PostgreSQL", "MySQL", "MongoDB", "Redis",
  "HTML", "CSS", "React", "Angular", "Vue", "Node.js", "Django", "Flask", "FastAPI", "Spring",
  ".NET", "GraphQL", "REST", "Git", "Linux", "Bash", "Docker", "Kubernetes", "Terraform",
  "AWS", "Azure", "GCP", "Spark", "Airflow", "Kafka", "Hadoop", "Pandas", "NumPy", "PyTorch",
  "TensorFlow", "scikit-learn", "Tableau", "Power BI", "Excel", "Figma", "ROS", "RTOS",
  "Embedded C", "FPGA", "Verilog", "VHDL", "PCB", "Unity", "Unreal", "Android", "iOS",
  "CI/CD", "Jenkins", "Jira", "Agile",
];

// Names that are also everyday words ("go", "rest", "spring") count only as written.
const EXACT = new Set(["c", "r", "go", "swift", "rust", "spring", "unity", "rest", "excel", "ruby"]);
const escape = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
// Letters, digits, + and # belong to a skill's name, so "C" never matches inside "C++" or "CSS".
const pattern = (skill) =>
  new RegExp(
    `(^|[^\\p{L}\\p{N}+#])${escape(skill)}(?![\\p{L}\\p{N}+#])`,
    EXACT.has(skill.toLowerCase()) ? "u" : "iu",
  );

const GROUPS = ["languages", "frameworks", "tools", "other"];

/** Your skills: the tools you listed in the profile, plus the tools of your projects. */
export function skillsOf(profile) {
  const named = [
    ...GROUPS.flatMap((group) => profile?.skills?.[group] ?? []),
    ...(profile?.projects ?? []).flatMap((project) => project.tools ?? []),
  ];
  const seen = new Map();
  for (const skill of named) {
    const name = String(skill).trim();
    if (name && !seen.has(name.toLowerCase())) seen.set(name.toLowerCase(), name);
  }
  return [...seen.values()];
}

/**
 * `have`: your skills the posting names. `missing`: common skills the posting names that your
 * profile does not. Both in the order they first appear in the posting.
 */
export function matchSkills(posting, profile) {
  const text = String(posting ?? "");
  const mine = skillsOf(profile);
  const at = (skill) => text.search(pattern(skill));
  const inPosting = (skill) => at(skill) >= 0;
  const byPlace = (a, b) => at(a) - at(b);
  const have = mine.filter(inPosting).sort(byPlace);
  const owned = new Set(mine.map((skill) => skill.toLowerCase()));
  const missing = KNOWN.filter((skill) => !owned.has(skill.toLowerCase()) && inPosting(skill))
    // "Embedded C" already says "C"; keep the longer name only.
    .filter((skill, _, all) => !all.some((other) => other !== skill && pattern(skill).test(other)))
    .sort(byPlace);
  return { have, missing, named: have.length + missing.length };
}
