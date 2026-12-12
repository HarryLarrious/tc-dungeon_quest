# tc-dungeon_quest

How combat, weapon stats and enemies work: [docs/combat-and-enemies.md](docs/combat-and-enemies.md).

DiamondFire dungeon-quest plot written in [Terracotta](https://github.com/Owlfroggy/terracotta)
(1.0.0-beta syntax, compiled with the VS Code extension `owlfroggy.terracotta`).

## Layout

```
tc-dungeon_quest/
├── .vscode/
│   ├── settings.json      # pins terracotta.version for this workspace
│   └── launch.json        # plotSize, plotIds guard — used by the extension (f5) and tc-check.sh
├── src/
│   ├── globals.tc         # `declare` each global/saved var once (scope must match usage:
│   │                      #   a `saved "x"` var needs `declare saved "x": type`, else it's `any`)
│   ├── events/
│   │   ├── startup.tc     # gameevent startup, playerevent join
│   │   └── combat.tc      # entityevent death, damage events
│   ├── quests/
│   │   ├── quests.tc      # quest registry + accept/progress/complete
│   │   └── rewards.tc     # reward granting
│   ├── dungeon/
│   │   └── dungeon.tc     # rooms, doors, progression
│   └── util/
│       └── util.tc        # shared helpers
└── .terracotta/           # compile metadata (gitignored, created by the extension)
```

The compiler scans the whole project directory **recursively**, so any
subfolder of `src/` works; an event (`playerevent`/`entityevent`/`gameevent`)
must be declared only once per project, so one file per feature is a convention,
not a requirement.

## Workflow

- **Edit** in VS Code with the Terracotta extension; autocomplete knows action names.
- **Validate** from the CLI with `~/.claude/skills/terracotta/scripts/tc-check.sh <file.tc|dir>`
  (runs the exact compiler binary the extension is configured with; it reads
  `plotSize` from `.vscode/launch.json`).
- **Clear plot** with `~/.claude/skills/terracotta/scripts/tc-clear.py` (Terracotta Client mod connected) — never
  run on a plot that already has non-Terracotta code.
- **Compile + place on the plot** with `~/.claude/skills/terracotta/scripts/tc-send.py` (Terracotta Client mod connected) — never
  run on a plot that already has non-Terracotta code.

## Config to fill in

- `plotSize` in `.vscode/launch.json`: Basic `50`, Large `100`, Massive/Mega/World `300`.
- `plotIds` in `.vscode/launch.json`: your plot's numeric id (guard against
  compiling to the wrong plot — the placeholder `0` blocks placement until set).
