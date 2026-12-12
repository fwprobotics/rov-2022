#!/bin/zsh
# Double-click this in Finder to start the ROV simulator on ../updated_six_thrusters.py, with the Lab window beside it.
# The first time, it sets up Python (pygame + numpy) in a "venv" folder here: about a minute, needs the internet.
# Close the simulator window to stop both. This Terminal window shows the simulator's messages (and any errors).

HERE="$(cd "$(dirname "$0")" && pwd)" || exit 1
cd "$HERE" || exit 1
SCRIPT="../updated_six_thrusters.py"

pause_and_quit() {
    echo
    read -k1 "?Press any key to close this window."
    exit 1
}

if [ ! -x venv/bin/python ]; then
    echo "First run: setting up Python for the simulator (about a minute)..."
    if ! /usr/bin/python3 -m venv venv; then
        echo "Could not set up Python. If macOS offered to install the Command Line Tools, install them and try again."
        rm -rf venv
        pause_and_quit
    fi
    if ! venv/bin/pip install -r requirements.txt; then
        echo "Could not install pygame and numpy. Check the internet connection and try again."
        rm -rf venv
        pause_and_quit
    fi
    echo "Setup done."
fi

if [ ! -f "$SCRIPT" ]; then
    echo "Can't find $SCRIPT (the joystick script, one folder up from rov-sim)."
    pause_and_quit
fi

echo "Starting the simulator on $SCRIPT ..."
"$HERE/run.sh" "$SCRIPT" &
SIM=$!
sleep 2
"$HERE/lab.sh" &
LAB=$!
wait $SIM                     # the simulator window was closed (Reload keeps the same process, so it keeps going)
kill $LAB 2>/dev/null         # close the Lab with it
