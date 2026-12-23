"""mutants.py: for each wrong body below, replace OLD by NEW in NAME/src/main.rt, prove it on the build machine and write the
verdict to out/mutants.txt. A contract is good when every wrong body is refused, so a line that says 'PROVED' is a hole."""
import subprocess, sys, io, tarfile, os, re
here = os.path.dirname(os.path.abspath(__file__))
dock = os.environ.get("DOCKSH", os.path.join(here, "../../vm/docker.sh"))
def sh(args, data=None):
    return subprocess.run([os.environ.get("BASH", "C:/Program Files/Git/bin/bash.exe"), dock] + args, input=data, capture_output=True, env={**os.environ, "MSYS_NO_PATHCONV": "1"})
M = {
 "overflow": [
  ("a + (b - a) / 2", "a / 2 + b / 2", "halves each, loses a carry"),
  ("a + (b - a) / 2", "b - (b - a) / 2", "rounds up instead of down"),
  ("a + (b - a) / 2", "a + (b - a) / 2 + 1", "one too many"),
 ],
 "inbounds": [
  ("Some(items[items.len() - 1])", "Some(items[0])", "first instead of last"),
  ("Some(items[items.len() - 1])", "None", "always None"),
 ],
 "larger": [
  ("if a < b { b } else { a }", "if a < b { a } else { b }", "the smaller"),
  ("if a < b { b } else { a }", "a", "always a"),
  ("larger(larger(a, b), c)", "larger(a, b)", "ignores c"),
  ("larger(larger(a, b), c)", "larger(larger(a, b), a)", "c replaced by a"),
 ],
 "sumlist": [
  ("sum += x as u64;", "sum += 1;", "counts instead of adding"),
  ("sum += x as u64;", "sum += x as u64 * 2;", "adds twice"),
  ("for &x in items {\n        sum += x as u64;\n    }", "for &x in items {\n        if x > 0 {\n            sum += x as u64;\n        }\n    }\n    sum += 1;", "one too many"),
 ],
 "binsearch": [
  ("return Some(mid);", "return None;", "never finds"),
  ("return Some(mid);", "return Some(low);", "wrong place"),
  ("if items[mid] < key {", "if items[mid] > key {", "searches the wrong half"),
  ("    None\n}", "    Some(0)\n}", "claims place 0 when missing"),
 ],
 "sorting": [
  ("xs[j] = held;", "xs[j] = 0;", "loses a number"),
  ("while i < xs.len() {", "while i < 2 {", "stops early"),
  ("xs[j - 1] = xs[j];", "xs[j - 1] = xs[j - 1];", "forgets one write"),
  ("xs[j - 1] > xs[j]", "xs[j - 1] < xs[j]", "sorts downward"),
 ],
 "reversal": [
  ("while i < n / 2 {", "while i < n / 4 {", "stops at a quarter"),
  ("items[i] = items[j];", "items[i] = items[i];", "forgets one write"),
  ("let j = n - 1 - i;", "let j = n - 2 - i;", "wrong partner"),
 ],
 "stack": [
  ("        if self.len == 0 {\n            None\n        } else {\n            self.len -= 1;\n            Some(self.cells[self.len])\n        }",
   "        self.len = 0;\n        None", "pop always None, and empties the stack"),
  ("        if self.len == 0 {\n            None\n        } else {\n            self.len -= 1;\n            Some(self.cells[self.len])\n        }",
   "        if self.len == 0 {\n            None\n        } else {\n            Some(self.cells[self.len - 1])\n        }", "pop forgets len -= 1"),
  ("Some(self.cells[self.len])", "Some(self.cells[0])", "pop returns the wrong cell"),
  ("            self.len += 1;\n            true", "            true", "push forgets len += 1"),
  ("self.cells[self.len] = x;", "self.cells[self.len] = 0;", "push writes the wrong number"),
  ("        if self.len == 8 {\n            false", "        if self.len == 8 {\n            true", "full stack says true"),
 ],
 "numparse": [
  ("c > b'9'", "c > b'8'", "rejects 9"),
  ("value * 10", "value * 16", "wrong base"),
  ("    if text.len() == 0 {\n        return None;\n    }\n", "", "empty text gives 0"),
  ("if value > 4294967295 {", "if value > 4294967294 {", "limit one too low"),
 ],
 "rle": [
  ("runs.push((v, n + 1));", "runs.push((v, n));", "forgets to count"),
  ("None => runs.push((b, 1)),", "None => runs.push((b, 2)),", "first run twice as long"),
  ("while k < run.1 {", "while k <= run.1 {", "decodes one too many"),
  ("out.push(run.0);", "out.push(0);", "decodes zeros"),
  ("decode(&encode(input))", "{ let _ = encode(input); Vec::new() }", "round trip returns nothing"),
 ],
 "euclid": [
  ("a = b;", "a = rest;", "wrong step"),
  ("    a\n}", "    b\n}", "returns b, which is 0"),
  ("let rest = a % b;", "let rest = a % b + 0 * a;\n        let _ = 1;", None),
 ],
 "calc": [
  ("        Expr::Num(0)\n    } else if is_num(&x, 1) {", "        Expr::Num(1)\n    } else if is_num(&x, 1) {", "zero times anything is 1"),
  ("    if is_num(&x, 0) {\n        y", "    if is_num(&x, 0) {\n        x", "0 + y gives 0"),
  ("    if is_num(&x, 0) {\n        y", "    if is_num(&x, 1) {\n        y", "drops a 1 from a sum"),
  ("Expr::Num(n) => Expr::Num(n),", "Expr::Num(_) => Expr::Num(0),", "turns numbers into 0"),
  ("eval(a).wrapping_add(eval(b))", "eval(a).wrapping_mul(eval(b))", "eval multiplies a sum"),
  ("    } else if is_num(&y, 1) {\n        x", "    } else if is_num(&y, 1) {\n        y", "x * 1 gives 1"),
 ],
}
M["euclid"] = [m for m in M["euclid"] if m[2]]
def run(name, old, new, why):
    src = open(f"{here}/{name}/src/main.rt", encoding="utf-8").read()
    assert old in src, (name, old)
    src = src.replace(old, new, 1)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        for root, dirs, files in os.walk(f"{here}/{name}"):
            dirs[:] = [d for d in dirs if d not in ("broken", "target")]
            for f in files:
                p = os.path.join(root, f); a = os.path.relpath(p, f"{here}/{name}").replace("\\", "/")
                if a == "src/main.rt":
                    b = src.encode("utf-8"); ti = tarfile.TarInfo(a); ti.size = len(b); t.addfile(ti, io.BytesIO(b))
                else:
                    t.add(p, a)
    sh(["exec", "-i", "examples1-box", "bash", "-c", f"rm -rf /w/run/{name} && mkdir -p /w/run/{name} && cd /w/run/{name} && tar xf -"], buf.getvalue())
    out = sh(["exec", "-i", "examples1-box", "bash", "/w/box-prove.sh", name]).stdout.decode("utf-8", "replace")
    code = re.search(r"^exit (\d+)", out, re.M).group(1)
    goals = re.findall(r"^    goal ([\w?-]+)", out, re.M)
    errs = [e for e in re.findall(r"^error: (.*)$", out, re.M) if "theorem" not in e]
    if code == "0":
        return "PROVED", ""
    return "refused", (", ".join(dict.fromkeys(goals)) if goals else "; ".join(e[:80] for e in errs))
names = sys.argv[1:] or list(M)
with open(f"{here}/out/mutants.txt", "a", encoding="utf-8") as f:
    for n in names:
        for old, new, why in M[n]:
            v, g = run(n, old, new, why)
            line = f"{n}\t{why}\t{v}\t{g}"
            print(line, flush=True); f.write(line + "\n")
