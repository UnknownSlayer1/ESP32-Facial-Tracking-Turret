#!/bin/zsh
# Run from this folder with its own Python, regardless of the Terminal directory.
cd -- "${0:A:h}" || exit 1
if [[ ! -x .venv/bin/python ]]; then
  print 'The project Python environment is missing. See README.md in this folder.'
  read -r '?Press Return to close. '
  exit 1
fi
print 'ESP32 face tracker: join Turret_Robot WiFi and leave USB connected.'
print 'Close Arduino Serial Monitor and other camera previews. Q or Esc stops tracking.'
.venv/bin/python turret_vision.py "$@"
result=$?
if (( result != 0 )); then
  print '\nTracking did not start or was interrupted. Check the message above.'
  print 'For an offline software check, run: ./"Start Tracking.command" --check'
  read -r '?Press Return to close. '
fi
exit "$result"
