# Play Honey Hop

From the repository root, start a private comparison.

```sh
uv run --frozen python -m scripts.companion.demo
```

Open [the game](http://127.0.0.1:8867/). Stop it with Ctrl+C. For a remote machine, forward the same port over your existing SSH connection. For example, run `ssh -N -L 127.0.0.1:8867:127.0.0.1:8867 your-host` on the laptop. There is no public listener.

1. Take a practice visit to Poppy. Follow the change in each flower's number. The jar keeps the amount you collected.
2. Start a fresh round. Click a flower or press 1, 2 or 3. Fill the jar exactly in three visits. You can pick a flower more than once.
3. Finish either way. Play the second version. The tabs preserve your round. Use **?** for the current rules or **Restart** for a clean attempt.
4. Choose a favorite or a tie. The maker logs appear side by side on larger screens. Each contains both original prompts, public responses, design choices, previews, command outcomes and an independent replay report. Open individual questions for exact tool arguments and replies.

Both submissions use the same brief, reference image, starter and amount of time. The two rule files are the final submissions. We added one guided practice move, a jar icon, the switcher, voting and the results view to both. Assignment is randomized on this device. The client includes both versions, so someone inspecting the source could learn the conditions. This is a demonstration. The [paired run](../../../research/companion/maker/README.md) has one maker per arm, no human preference result and spoilers.

## Feedback

Submitting the form sends the pair identity, a random vote ID, assignment, first completed routes, choice and optional note to this server. Progress before submitting stays in the browser. A lost acknowledgement triggers an automatic retry with the same ID. The server accepts a repeated vote only if all fields match. It exposes no ballot reader over HTTP. Read your own local results in the terminal.

```sh
uv run --frozen python -m scripts.companion.demo --votes
```

The database lives at `~/.local/share/funatlas/ballots/honey-hop.sqlite3` with owner-only permissions. Ballots are private, unverified opinions. They never update shared references. No accounts, unique-player check or voting security beyond loopback and browser origin checks are provided. Use a trusted machine. Clearing this site's storage clears the local assignment. It cannot delete votes already saved on the host.

To make an independent file that cannot send feedback, choose a new path.

```sh
uv run --frozen python -m scripts.companion.demo --out dist/Honey-Hop.html
```

The file includes original vector artwork, Fredoka with its [OFL notice](../../../research/companion/maker/game/assets/OFL.txt), and both game reports. Local file storage depends on the browser. An unsaved vote is lost when you close a tab with storage disabled.
