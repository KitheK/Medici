// Save as the user types: one save at a time, the newest text wins, and nothing typed is dropped.

/** Run `fn` after `ms`, or straight after the current task when `ms` is 0. */
export function later(fn, ms) {
  if (ms > 0) return setTimeout(fn, ms);
  queueMicrotask(fn);
  return null;
}

/**
 * `save(content, {last})` returns the warnings. `show(state, detail)` hears "saving", "saved"
 * (with warnings) and "failed" (with the error); failed text stays waiting for the next try.
 */
export function createSaver({ save, show, delay }) {
  let waiting = null; // newest content not yet saved
  let running = null; // the save under way
  let timer = null;
  let failed = false;
  let stopped = false;

  async function run({ last = false } = {}) {
    clearTimeout(timer);
    timer = null;
    while (running) await running;
    if (waiting === null) return;
    const content = waiting;
    waiting = null;
    show("saving");
    running = (async () => {
      try {
        const warnings = await save(content, { last });
        failed = false;
        if (waiting === null) show("saved", warnings);
      } catch (error) {
        failed = true;
        waiting ??= content; // a newer edit already holds everything typed
        show("failed", error);
      }
    })();
    await running;
    running = null;
    if (waiting !== null && !failed) await run({ last });
  }

  return {
    change(content) {
      waiting = content;
      clearTimeout(timer);
      if (!stopped) timer = later(() => run(), delay);
    },
    /** The editor is closing. Call `flush` first: a save already under way still finishes. */
    stop() {
      stopped = true;
      clearTimeout(timer);
      timer = null;
    },
    retry: () => run(),
    flush: (options) => run(options),
    unsaved: () => waiting !== null || running !== null,
  };
}
