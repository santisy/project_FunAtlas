# Play Honey Hop

Play two versions of the same three-move game. One coding agent could consult FunAtlas. The other worked from the same brief and art without it. Your task is to choose which version you would play again.

Start the local server from the repository root.

```sh
uv run --frozen python -m scripts.companion.demo
```

Open [the game](http://127.0.0.1:8867/). Stop it with Ctrl+C. For a remote machine, forward the same port over your existing SSH connection. For example, run `ssh -N -L 127.0.0.1:8867:127.0.0.1:8867 your-host` on the laptop. There is no public listener.

1. In each version, pick **Poppy** for one practice visit. A flower’s number shows how much honey it offers on your next visit. Changing an offer leaves the honey already in your jar untouched.
2. Press **Start my 3 visits** to begin with an empty jar. Click a flower or press **1**, **2** or **3**. Collect exactly the target amount in three visits. Going over also counts as a loss. You can pick the same flower again.
3. Win or lose, switch between **Test A** and **Test B** using the tabs. Each keeps its own progress. Use **?** to check the current rules or **Restart** to play that round again.
4. After one round of each version, select **Test A**, **Test B** or **No favorite** and press **Save and show the makers**. The results reveal which agent had access to FunAtlas. On larger screens the two logs appear side by side. Each includes the initial and revision prompts, public replies, decisions, previews, command outcomes and a separate replay report. Expand a tool call to see the arguments and reply.

The two agents had the same starting files, reference image and time limits. They used different amounts of time. Their final rule files drive the two versions. We added one guided practice move, a jar icon, the switcher, voting and the results view to both. Your browser randomizes which build appears as **Test A**. The research report’s slot numbers do not tell you which tab you saw. The client includes both versions, so someone inspecting the source could learn the conditions. This is a demonstration. The [study report](../../../research/companion/maker/README.md) covers one agent per condition and reveals both solutions. The report contains no human preference results.

## Feedback

**When you use the local server**, submitting the form sends the pair identity, a random vote ID, assignment, first completed routes, choice and optional note to this server. Progress before submitting stays in the browser. A lost acknowledgement triggers an automatic retry with the same ID. The server accepts a repeated vote only if all fields match. It exposes no ballot reader over HTTP. Read your own local results in the terminal.

```sh
uv run --frozen python -m scripts.companion.demo --votes
```

The database lives at `~/.local/share/funatlas/ballots/honey-hop.sqlite3` with owner-only permissions. Ballots are private, unverified opinions. They never update shared references. No accounts, unique-player check or voting security beyond loopback and browser origin checks are provided. Use a trusted machine. Clearing this site's storage clears the local assignment. It cannot delete votes already saved on the host.

**When you open the standalone HTML file**, votes stay in your browser. To build a copy, choose a new output path.

```sh
uv run --frozen python -m scripts.companion.demo --out dist/Honey-Hop.html
```

The file includes original vector artwork, Fredoka with its [OFL notice](../../../research/companion/maker/game/assets/OFL.txt), and both game reports. Local file storage depends on the browser. An unsaved vote is lost when you close a tab with storage disabled.
