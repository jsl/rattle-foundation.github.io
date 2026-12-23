// The one script of this site. It loads nothing but the worker, and the worker loads the checker only when somebody presses Check.
// The text is handed to the worker of this tab and goes nowhere else.
(() => {
  const $ = (id) => document.getElementById(id);
  const root = $("try");
  const source = $("source");
  const examples = {
    right: "from std.Nat use ℕ, zero, ◌+◌\nfrom std.Path use refl, ◌≡◌\n\nadd-zero : (n : ℕ) → n + zero ≡ n\nadd-zero n = refl\n",
    wrong: "from std.Nat use ℕ, zero, suc, ◌+◌\nfrom std.Path use refl, ◌≡◌\n\nadd-one : (n : ℕ) → n + suc zero ≡ n\nadd-one n = refl\n",
  };
  // Match the book and Rattle Shed. Split before decoding so + and encoded & stay in the proof.
  function loadProof(initial) {
    const hash = location.hash;
    if (!hash.startsWith("#proof=")) return;
    if (busy) {
      drop();
      idle();
    }
    hide();
    const encoded = hash.length <= 8000 ? hash.slice(7).split("&", 1)[0] : "";
    let text;
    try {
      text = decodeURIComponent(encoded);
    } catch {
      text = "";
    }
    if (!text) {
      if (initial) source.value = "";
      say(initial ? "Invalid or empty proof link." : "Invalid or empty proof link. Editor unchanged.");
      return;
    }
    source.value = text;
    say("Shared proof loaded. Press Check.");
  }

  // A module with one `try_table`: a browser that cannot validate it has no WebAssembly exceptions, and the checker needs them.
  const probe = new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0, 1, 4, 1, 96, 0, 0, 3, 2, 1, 0, 10, 8, 1, 6, 0, 31, 64, 0, 11, 11]);
  const can = typeof Worker === "function" && typeof DecompressionStream === "function" && typeof WebAssembly === "object" && WebAssembly.validate(probe);
  let busy = false;
  window.addEventListener("hashchange", () => loadProof(false));
  loadProof(true);
  if (!can) {
    $("unsupported").hidden = false;
    $("check").disabled = true;
    return;
  }
  const megabytes = Number(root.dataset.megabytes);
  const buttons = [...root.querySelectorAll("[data-example]")];
  let worker = null;
  let last = 0;          // the number of the last check: counted up for ever, so that no answer is taken for another check's
  let checked = null;    // the text that was sent: a verdict stands only beside exactly this text

  function say(text) { $("progress").textContent = text; }

  function show(kind, result, meaning, said) {
    const box = $("verdict");
    box.hidden = false;
    box.className = `verdict ${kind}`;
    $("result").textContent = result;
    $("meaning").textContent = meaning;
    $("said").textContent = said;
    $("said").parentElement.hidden = said === "";
  }

  function hide() { $("verdict").hidden = true; }

  function idle() {
    busy = false;
    $("check").disabled = false;
    $("stop").disabled = true;
    source.readOnly = false;
    for (const b of buttons) b.disabled = false;
  }

  function working() {
    busy = true;
    $("check").disabled = true;
    $("stop").disabled = false;
    source.readOnly = true;
    for (const b of buttons) b.disabled = true;
  }

  function drop() {
    worker?.terminate();
    worker = null;
  }

  /** The declarations that the checker says it admitted, from its summary line, or null if there is none. */
  function admitted(text) {
    const m = /(\d+) declaration\(s\) admitted/.exec(text);
    return m ? Number(m[1]) : null;
  }

  function answer(m) {
    const seconds = (m.ms / 1000).toFixed(1);
    const said = m.text.trim();
    if (source.value !== checked) {
      // cannot happen while the editor is read-only; if it does, the answer is for another text
      hide();
      say("The text has changed. Press Check.");
    } else if (m.failedToLoad) {
      show("unsettled", "The checker did not load.", "Nothing was checked. Try again, or check your connection.", m.trap);
      say("");
    } else if (m.status === 0 && admitted(said) === 0) {
      show("unsettled", "Nothing to check.", "The text has no declaration, so there is nothing that AnTT could accept or refuse.", said);
      say("");
    } else if (m.status === 0 && admitted(said) === null) {
      // exit status 0 without the checker's own summary: not a verdict that this page will call a yes
      show("unsettled", "No verdict.", "The checker ended without saying what it admitted.", said);
      say("");
    } else if (m.status === 0 && (/(\d+) with holes/.exec(said)?.[1] > 0 || /(\d+) axioms?\b/.exec(said)?.[1] > 0)) {
      // a hole or an axiom is not a proof: this page does not call it a yes
      show("unsettled", "No verdict.", "The text has a hole or an axiom, so it is not a finished proof.", said);
      say("");
    } else if (m.status === 0) {
      show("proved", "Accepted.", `AnTT checked every declaration in ${seconds} s.`, said);
      say("");
    } else if (m.status === 1) {
      show("refused", "Refused.", `AnTT does not accept this text. It answered in ${seconds} s.`, said);
      say("");
    } else if (m.status === null) {
      const stack = /call stack/i.test(m.trap || "");
      show("unsettled", "No verdict.", stack
        ? "The browser’s own stack ran out before the checker’s limit did. That says nothing about whether your text is right."
        : "The checker stopped before it could answer. That says nothing about whether your text is right.", said);
      say("");
      drop();
    } else {
      show("unsettled", "No verdict.", "The checker could not tell, and its words say why. That says nothing about whether your text is right.", said);
      say("");
    }
    idle();
  }

  function start() {
    const mine = new Worker("/try/worker.js", { type: "module" });
    worker = mine;
    mine.onmessage = ({ data }) => {
      if (mine !== worker || data.id !== undefined && data.id !== last) return;   // an old worker or an old check
      if (data.type === "loading") {
        say(`Loading the checker: ${Math.min(megabytes, data.bytes / 1e6).toFixed(1)} of ${megabytes} MB`);
      } else if (data.type === "checking") {
        say("Checking…");
      } else if (data.type === "done" && busy) {
        answer(data);
      }
    };
    mine.onerror = () => {
      if (mine !== worker) return;
      drop();
      show("unsettled", "The checker did not load.", "Nothing was checked. Try again, or check your connection.", "");
      say("");
      idle();
    };
  }

  $("check").addEventListener("click", () => {
    if (busy) return;
    if (!worker) start();
    last += 1;
    checked = source.value;
    working();
    hide();
    say("Starting…");
    worker.postMessage({ type: "check", id: last, version: root.dataset.version || "1", source: checked });
  });

  $("stop").addEventListener("click", () => {
    if (!busy) return;
    drop();
    hide();
    say("Stopped. Nothing was decided.");
    idle();
    $("check").focus();
  });

  // A verdict stands only beside the text that was checked.
  source.addEventListener("input", () => {
    if (!$("verdict").hidden) {
      hide();
      say("The text has changed. Press Check.");
    }
  });

  for (const b of buttons) {
    b.addEventListener("click", () => {
      if (busy) return;
      source.value = examples[b.dataset.example];
      hide();
      say("");
    });
  }
})();
