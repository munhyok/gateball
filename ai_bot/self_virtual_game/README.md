# Step 12 — PC simulator chat and debug HUD
Complete replacement for the separate step-11 simulator folder only. Installer backs up an existing self_virtual_game directory. Original game, ROS packages, Agent, motion, camera, DDS settings and ROS_DOMAIN_ID=60 are unchanged.

- Right: translucent local AI strategy chat, automatically logs actual plan angle/power/target/distance and game scoring result; accepts text questions about those records. Not GPT or microphone.
- Left: translucent debug panel, off by default. Open settings (gear), click 디버깅창 보기. Click again to hide or use 닫기 on the panel. Records are retained while hidden. Opening settings pauses the simulation; closing resumes it. Existing resolution setting applies for the current simulation session only.
- Both panels reset their history when the game restarts. Debug messages include planned geometry check, model endpoint, phase, scoring and simulator-internal endpoint error; no physical measurement or actual robot safety verification. Full stdout/stderr still goes to the existing self_virtual_logs folder.
- No change to strategy_math.py or sim_engine.py. Reference board still completes with 6 shots, 5 points. 13 original (including augmented state transition/journal assertions) + 13 journal/geometry tests passed on reconstructed project. Qt widget test supplied but not executed in author environment because PyQt5 is unavailable. Full 3D rendering has not been verified.

```bash
python3 install.py --check
python3 install.py
bash ~/gateball/self_virtual_game/run.sh --check
bash ~/gateball/self_virtual_game/run.sh
```
No colcon build, robot, camera, database, API or ROS nodes required. `--check` runs Python tests, Qt offscreen widget smoke test and import checks. Close any running simulator before updating. Restart using existing 다시 button.
