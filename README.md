# TypeFight

A 3D fighting game where every word you type is a punch.

**Mohammad Kohistani** · Temple University · Class of 2030 (Spring) · Cybersecurity Major

🎥 **Video (quick gameplay):** https://youtu.be/BuSHgxkseWs

🎥 **Full walkthrough (9 min):** https://youtu.be/gMk6aWFRsCc

## What is it?

Type Fight is a 3D fighting game where your keyboard is your weapon. Two fighters face each other in an
arena, and the only way to attack is to type the word on screen correctly and quickly. Type fast and
your fighter lands heavy blows; make a typo and your fighter stumbles and has to start the word again.

It's a typing trainer disguised as a fighting game. The computer opponent always types **just a little
faster than you**, so the only way to keep winning is to keep getting faster.

## Features

- Realistic 3D fighters with full animations, and two arenas you can explore before a match
- A computer opponent that learns your typing speed and always stays one step ahead
- Heavier punches the faster you type, plus SUPER punches when your meter is full
- Online multiplayer to challenge a friend
- Best-of-five rounds, a live announcer, music and sound effects

## How to play

1. Install the engine: `py -V:3.13 -m pip install panda3d panda3d-gltf`
2. Launch the game: `py -V:3.13 main.py`
3. Choose your fighter and arena, then press **START FIGHT**.
4. Type the words as they appear. Every completed word is a punch, and a wrong letter restarts the word.

> **Note:** The 3D models, arenas and sounds are not included in this repository because of their licenses. The videos above show the full game in action.

## The logic

- **Typing speed** uses the standard WPM formula, where 5 letters count as one word:
  `WPM = letters ÷ 5 ÷ seconds × 60`. A 10-letter word typed in 2 seconds is 60 WPM.
- **Damage:** each word deals 6 damage, and each fighter starts with 100 HP.
- **Speed tiers:** up to 90 WPM, every word is a punch. From 91 to 180 WPM, every two words become one
  punch with double damage, and from 181 to 270 WPM, every three words become one punch with triple damage.
- **The computer:** the first fight measures your speed while the computer holds back. After that, it
  always types 2 WPM faster than your best.

## What I learned

- **Time management:** every feature took longer than I expected, so I learned to plan ahead, set
  priorities and test as I went.
- **Game windows:** how a game engine (Panda3D) opens a window and keeps the game running frame by frame.
- **Animation and 3D design:** how characters move with skeletons, and how to build arenas, cameras and
  backgrounds.
- **Typing speed:** how the standard words-per-minute calculation works.

## Use of AI

When I started this project, I had no idea where to begin. I could either search for answers online or
ask an AI, and searching would have taken much longer, so I used Claude to help program the game. That
said, I didn't simply copy and paste its code. Along the way, I learned how to open a game window, how to
calculate words per minute, how to build the health bars, and how to add the backgrounds and characters.
Most of the code was written with AI to speed up the work, and there is still plenty for me to learn.
The announcer's voice was created with Fish Audio's AI voices, and the background pictures were
generated with AI.

## Challenges

The first version of the game was just a few odd-looking shapes, with no music and no sound effects. The
second version looked more like real fighters, but I wanted something realistic. That led me to
**Mixamo**, where I found characters and animations, and to **Sketchfab**, where I found two detailed
arenas.

Next, I realized that easy, medium and hard difficulty levels don't actually help players improve. I
replaced them with a computer opponent that adapts to the player, always typing 2 WPM faster than their
best, so they're always pushed to get better.

Finally, because every word was a punch, very fast typists sent punches faster than the animations could
play, and the fights looked broken. I solved this by combining words into fewer, stronger punches at high
speeds. The total damage stays the same, but every animation now has time to finish.

The hardest parts were the sound effects and the animations. In total, I spent close to 100 hours
programming and testing this game.

## Credits

- Characters and animations: **Mixamo** by Adobe
- "Ancient Chinese Arena" by **zhuoyi0904** and "Hell arena" by **3DMAN**, from Sketchfab (CC BY 4.0)
- Announcer: "Game Announcer" voice, made with **Fish Audio**
- Music: "Gaming Music" by **kiravale**, from Pixabay
- Background pictures (skies and menu backgrounds): generated with AI
- Engine: **Panda3D**
