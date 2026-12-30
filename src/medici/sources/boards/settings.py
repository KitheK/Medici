"""What the job-board source keeps and how much it reads. Change the rules here only."""

from datetime import timedelta

from medici.sources.boards.roles import is_tech_internship

# Which jobs are kept, besides being in Canada. Called with (title, team=..., job_type=...); see
# roles.py. The two listing repositories have their own age limit, in `lists/common.py`.
# The owner's rule of 2026-12-21: tech internships and co-ops, whatever their posting date.
ROLE_FILTER = is_tech_internship
MAX_POSTING_AGE: timedelta | None = None  # None: any date, and roles with no date are kept

MAX_ROLES = 200
# Boards read in one refresh. All 1,058 behind the lists took 8 minutes on 2026-12-30, with each
# host read at the same time as the others.
BATCH = 1500
MAX_FEED_CHARS = 32 * 1024 * 1024
