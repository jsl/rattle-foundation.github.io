mk () 
{ 
    n=$1;
    mkdir -p $n/src $n/proofs $n/specs $n/broken/src;
    printf '{\n  "name": "%s",\n  "version": "0.1.0",\n  "crates": {\n    "%s": {\n      "path": ".",\n      "deps": [\n        "std"\n      ]\n    }\n  }\n}\n' $n $n > $n/Rattle.json;
    printf -- '-- Turns on the default tactic, which tries to prove every goal that your contracts leave open.\npub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic\n' > $n/proofs/Lib.antt;
    printf '/target\n' > $n/.gitignore
}
