# Combat and enemies

What is built is marked **built**; the rest is the plan, to be settled as we get to it.

## Damage (built)

Minecraft's melee damage isn't used. A swing lands when its blade passes the
front, and hits every enemy within the weapon's reach and arc, centred on where
the player looks.

    damage = 50 per second x seconds the swing takes in a combo x power multiplier
    power multiplier = 1 + 2% x (player's physical power + weapon's physical power)

- Every weapon does the same damage per second before stats. The time comes from
  the swing's own clip, so retiming a swing in the editor rebalances it.
- Swings use physical power. Spell power is for spells, stamina for health.
- The flat 2% is a placeholder (`powerMulti` in `src/combat/damage.tc`).

| Weapon | Reach | Arc | Full combo |
|---|---|---|---|
| Sword | 2.7 blocks | 120° | 38 ticks, 3 swings |
| Dagger | 2.2 | 100° | 28 ticks, 3 swings |
| Greatsword | 3.2 | 150° | 36 ticks, 2 swings |
| Scythe | 3.2 | 150° | 43 ticks, 2 swings |

## Weapon stats (built)

1. Points = (5 + 2 x level) x rarity multiplier, rounded down.
2. Each point goes to a random stat, by the weapon's odds.
3. Bonus points = 1 + level / 3, rounded down. Each adds the rarity's bonus value
   to a stat the player picks (at the blacksmith: his menu opens when you walk into the smithy).

| Weapon | Spell | Physical | Stamina |
|---|---|---|---|
| Sword | 20% | 60% | 20% |
| Greatsword | 20% | 20% | 60% |
| Dagger, scythe | 42% | 42% | 16% |

| Rarity | Drop chance | Points | Each bonus point |
|---|---|---|---|
| Common | 55% | x1 | +1 |
| Uncommon | 25% | x1.25 | +2 |
| Rare | 13% | x1.5 | +3 |
| Epic | 6% | x2 | +4 |
| Legendary | 1% | x2.5 | +5 |

All of these are in `src/combat/weapons.tc`.

## Enemies

**Built:** a list of enemies with health, size, a bar and damage numbers
(`src/enemies/enemies.tc`), and the training dummy on top of it. An enemy is not a
Minecraft mob: it is a set of displays that plot code moves.

**Each enemy, when we get to it:**

1. Model: agree on the look, then build and texture it.
2. Rig and clips: idle, walk, run, each attack, hurt, stagger, death.
3. Numbers: level, health, damage, speed, reach, drops.
4. Behaviour: what makes fighting it different from the others.

**AI.** Each enemy thinks a few times a second and always knows why it is doing
what it does:

- *Senses*: sees players in front of it with a clear line, hears them run or swing
  nearby, and remembers where it last saw them.
- *Moves*: finds its way round walls, keeps the distance its attacks want, circles
  rather than queueing behind its friends, and backs off when it is hurt.
- *Decides*: scores its options (close in, attack, circle, bait, dodge, retreat,
  call for help) from distance, its health, what the player is doing and what it did
  last, with some randomness so it can't be learned by heart.
- *Reacts*: steps back from a swing it sees coming, punishes a missed heavy swing,
  presses a player who is low or cornered. Reactions take a human amount of time.
- *Plays fair*: every attack has a visible wind-up, and only a couple of enemies
  attack one player at a time.

## Still open

- How player stats scale, and what stamina gives in health.
- What else sets a weapon's points besides rarity and level.
- Player health, being hit, dodging and dying (players take no damage yet).
- Spells.

## Testing commands

- `@weapon [kind] [rarity] [level]`: roll a weapon
- `@upgrade`: open the blacksmith's upgrade menu anywhere (it opens by itself when you walk into the smithy)
- `@balance`: each weapon's combo damage per second without stats, and one hit on the first dummy
- `@dummy`: put an extra dummy where you stand (the three in the training yard stay)
- `@levelreset`: back to level 1 with no stats (coins stay)
