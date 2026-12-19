# FunAtlas replay check

A small offline checker for one historical replay claim. The four examples below use two rules of the same recorded puzzle. The same input sequence loses and the previous repair wins under both rules. The smallest repair changes.

| Rule | Original | Winning example | Fewest edits | Latest first change |
|---|---|---|---:|---:|
| Neighbors | 33414 | 33124 | 2 | move 3 |
| Spoon | 33414 | 33412 | 1 | move 5 |

Open a terminal in the directory containing `verify.py`. Use Python 3.10 or later. These commands do not install packages or start a web service.

```sh
python3 -I -S verify.py examples/neighbors-latest.json
python3 -I -S verify.py examples/spoon-latest.json
python3 -I -S verify.py examples/neighbors-fewest.json
python3 -I -S verify.py examples/spoon-fewest.json
```

Each number is a button position. A complete recording contains every legal menu, the played buttons, a Boolean goal flag and the SHA-256 identifier of the corresponding observation. The supplied loss and one win prove a one-button repair. Ruling out every later change or smaller repair can require more observations. Neighbors takes 17 records for each question, with different subsets. Spoon takes just two.

Use `--expect` to check an independently trusted digest of the canonical proof object, `--revision` for the expected brief and `--scope` for a JSON file containing the expected scope. The printed digest sorts object keys, removes insignificant whitespace and uses UTF-8. The local checksum file covers the exact **file bytes**, a different representation. It has no external signature.

The six numbered examples are historical snapshots of a separate three-question demonstration per rule. The demonstration clients explicitly withdrew those histories afterward. A successful offline check cannot restore a withdrawn answer. Always check the active version, original recordings, complete menus, player control, fixed reset and outstanding disputes before acting. A missing option omitted consistently can mislead this verifier. It checks sufficiency for the stated objective. It cannot establish the authenticity of a recording, how enjoyable a game is, or what would happen on a new build.

The full Decision Lab packet includes the browser observations, paired comparison, test code, MCP client and all limitations. No game or model credentials are needed here.
