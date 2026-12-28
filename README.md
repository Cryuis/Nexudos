# Diablo Remake

An isometric action RPG prototype made with Python and Pygame Community
Edition (pygame-ce).

The world is a large island of 240 x 195 tiles. A walled town with a market
stands at the mouth of a river, with rice fields to the west, a farm plateau and
a cave to the north, limestone mountains with waterfalls and old ruins beyond,
docks on the east coast, and three smaller islands offshore. Open the **MAP**
panel to see all of it with the names of its places.

## Screenshot

![World editor showing the isometric map and tile palette](./screenshot/worldedit.png)

## Setup

From the project directory, install the dependency:

```shell
python -m pip install -r requirements.txt
```

## Play

Start the game with:

```shell
python main.py
```

### Launcher.exe and DiabloGame.exe

The `.exe` files contain Python and pygame, not the game. They run the real
`main.py`, so changing the game never requires exporting again.

- **Launcher.exe** checks GitHub for the latest push to `main`, downloads the
  files that changed into a `game` folder beside it, and runs
  `game/main.py`. This is the only file another computer needs. Put it in an
  empty folder; the first start downloads the whole game.
- **DiabloGame.exe** runs the `main.py` beside it straight away, including
  changes that are not pushed yet. It does not update anything.

Run `build_exe.bat` to rebuild them only after changing `launcher.py` or adding
a package to `requirements.txt`. Pushing either change to `main` also rebuilds
them on GitHub and publishes them on the repository's Releases page.

### Game controls

- **Left-click a tile:** Move there, routing around trees and practice dummies.
- **Hold left-click and move the cursor:** Follow the cursor's latest tile.
  Release to finish moving to the last valid destination.
- **Click a practice dummy:** Move into melee range and attack. Keep holding to
  repeat attacks; the dummy takes 10 damage per hit and recovers after reaching
  zero health.
- **WASD or arrow keys:** Step around the map. Press two direction keys
  together to move diagonally.
- **Enter your tent:** Walk onto the player tent in the settlement. The hut
  fades away to reveal the furnished interior, shelves, jars, table, and your
  character inside.
- **Enter a house:** Walk into the cottage's doorway on its front wall. The game
  switches to a furnished room inside, with a plank floor, a stone hearth and
  firewood, a bed, a chest, a table with a stool, and a barrel and pots. Walk
  onto the doorway at the front of the room to step back outside. Click the
  chest to open the chest HUD containing a Pickaxe, Axe, Hoe, Spinach Seeds,
  and a Watering Can; click an item or **TAKE ALL** to move it into your pack,
  then select a belt slot and click a pack item to equip it. Click the alchemy
  table to see discovered recipes. Find crafting materials to reveal recipes
  for Healing Potions and Mana Potions. Put a potion on the belt, ready it, and
  click the world to drink it.
- **Sail to the islands:** Walk to the torch at the end of a pier. The boat
  takes you across; walk to the end of the island's pier to come back.
- **CHAR / QUESTS / MAP / INV / SPELLS:** Open that HUD panel. The active
  button stays highlighted in gold. Click the same button again, or press
  Escape, to close it.
- **Number keys 1–7 and 0:** Ready or stow the matching numbered slot in the
  HUD's belt. The readied slot uses its lit selected frame.
- **MENU:** Pause the game and choose Resume or Quit.
- **Hover a globe:** Read the current health or mana total.
- **Belt slots:** Hover one of the item slots along the top of the HUD to read
  its tooltip. Click the hoe to ready it; click it again to stow it. Click a
  belt slot to ready it, then click an item in the INV pack to move that item
  onto the belt; the slot's previous item (such as the hoe) returns to the
  pack. With no slot readied, a pack item drops into the first empty slot.
- **Till soil:** With the hoe readied, click an adjacent grass or dirt tile.
  The warrior swings the hoe and the tile turns into tilled, furrowed ground.
- **Sow seeds:** Take the spinach seeds from the cottage chest, put them on
  the belt, and ready them. Click an adjacent tilled tile and the seeds are
  planted into it, turning the furrows into sown ground; each planting uses
  one seed.
- **Escape:** Close an open panel, or quit when none is open.

Movement stays on the tile grid. Trees and practice dummies block movement,
and diagonal paths cannot pass between blocked corners.

## Edit the world

Start the world editor with:

```shell
python world_editor/worldeditor.py
```

- **Select a palette item:** Left-click it.
- **Find an item:** Click the search field and type a tile or object name.
- **Paint a tile:** Left-click a map tile.
- **Erase a tile:** Right-click it.
- **Browse the palette:** Scroll while the pointer is over the palette.
- **Pan the map:** Drag with the middle mouse button, use the arrow keys, or
  scroll the wheel while the pointer is over the map (Shift+wheel pans sideways).
- **Export:** Press **Ctrl+S** or click **Export World** to save `world.json`.
- **See the whole map:** Press **Tab**, then click where you want to go.
- **Move faster:** Hold Shift with the arrow keys.
- **Reload:** Press **L** or click **Load Exported World**.
- **New map:** Press **N** or click **New Empty World**.
- **Escape:** Quit.

Select **Tree (blocks)** or **Practice dummy** from the palette to place an
obstacle. Select **Rock (blocks)** to place a boulder from
`assets/tiles/rock.png`; big rocks block a 2 x 2 tile base, and small rocks
block one tile. The practice dummy uses an idle animation from
`assets/char/mummy.png`. **Weeds (decorative)** can be placed as small,
non-blocking tufts.
Select **Player tent (enterable)** to place your walk-in tent; unlike the other
settlement props it does not block movement, so you can step inside. Select
**House** to place a timber cottage that occupies and blocks a 5 x 5 tile
footprint, except for the doorway on its front wall. Tiles from
both `assets/tiles/outdoor.png` and the newer `assets/tiles/outdoor_2.png` are
available in the searchable palette.
The editor displays tile outlines to help with placement; they are hidden during
gameplay.

`tools/big_map/build_world.py` lays out the whole island again from scratch. It
replaces `world.json`, including everything painted in the editor. The other
files there paint the scenery and ground tiles.

The editor and game share `world.json`: export your edits before starting the
game to play the updated map.
