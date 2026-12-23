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
  // A module with one `try_table`: a browser that cannot validate it has no WebAssembly exceptions, and the checker needs them.
  const probe = new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0, 1, 4, 1, 96, 0, 0, 3, 2, 1, 0, 10, 8, 1, 6, 0, 31, 64, 0, 11, 11]);
  const can = typeof Worker === "function" && typeof DecompressionStream === "function" && typeof WebAssembly === "object" && WebAssembly.validate(probe);
  if (!can) {
    $("unsupported").hidden = false;
    $("check").disabled = true;
    return;
  }
  const megabytes = Number(root.dataset.megabytes);
  let worker = null;
  let running = 0;
  let loaded = 0;

  const say = (text) => { $("progress").textContent = text; };

  function show(kind, result, meaning, said) {
    const box = $("verdict");
    box.hidden = false;
    box.className = `verdict ${kind}`;
    $("result").textContent = result;
    $("meaning").textContent = meaning;
    $("said").textContent = said;
    $("said").parentElement.hidden = said === "";
  }

  function finish() {
    running = 0;
    $("check").disabled = false;
    $("stop").disabled = true;
  }

  function answer(m) {
    const seconds = (m.ms / 1000).toFixed(1);
    if (m.failedToLoad) {
      show("unsettled", "The checker did not load.", "Nothing was checked. Try again, or check your connection.", m.trap);
    } else if (m.status === 0) {
      show("proved", "Accepted.", `AnTT checked every declaration in ${seconds} s.`, m.text.trim());
    } else if (m.status === 1) {
      show("refused", "Refused.", `AnTT does not accept this text. It answered in ${seconds} s.`, m.text.trim());
    } else if (m.status === null) {
      const stack = /call stack/i.test(m.trap || "");
      show("unsettled", "No verdict.", stack
        ? "The browser’s own stack ran out before the checker’s limit did. That says nothing about whether your text is right."
        : "The checker stopped before it could answer. That says nothing about whether your text is right.", m.text.trim());
      worker?.terminate();
      worker = null;
    } else {
      show("unsettled", "No verdict.", "The checker could not tell, and its words say why. That says nothing about whether your text is right.", m.text.trim());
    }
    say("");
    finish();
  }

  function start() {
    worker = new Worker("/try/worker.js", { type: "module" });
    worker.onmessage = ({ data }) => {
      if (data.type === "loading") {
        loaded = data.bytes;
        say(`Loading the checker: ${Math.min(megabytes, loaded / 1e6).toFixed(1)} of ${megabytes} MB`);
      } else if (data.type === "checking") {
        say("Checking…");
      } else if (data.type === "done" && data.id === running) {
        answer(data);
      }
    };
    worker.onerror = () => {
      worker = null;
      show("unsettled", "The checker did not load.", "Nothing was checked. Try again, or check your connection.", "");
      say("");
      finish();
    };
  }

  $("check").addEventListener("click", () => {
    if (!worker) start();
    running += 1;
    $("check").disabled = true;
    $("stop").disabled = false;
    $("verdict").hidden = true;
    say("Starting…");
    worker.postMessage({ type: "check", id: running, version: root.dataset.version || "1", source: source.value });
  });

  $("stop").addEventListener("click", () => {
    worker?.terminate();
    worker = null;
    $("verdict").hidden = true;
    say("Stopped. Nothing was decided.");
    finish();
    $("check").focus();
  });

  for (const b of root.querySelectorAll("[data-example]")) {
    b.addEventListener("click", () => {
      source.value = examples[b.dataset.example];
      $("verdict").hidden = true;
      say("");
    });
  }
})();
