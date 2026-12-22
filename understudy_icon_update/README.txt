UNDERSTUDY - U ICON UPDATE

Close Understudy first. Extract this zip into the existing understudy
repository and run understudy_icon_update/install.py using the existing
virtual environment Python.

The installer keeps all application features and themes, copies the U icon
into understudy2/assets, sets the Windows application ID and Qt icon, and
creates or updates Understudy shortcuts on the desktop and Start menu.
It backs up app.py and any replaced icon in the sibling
understudy-update-backups folder. It requires no new Python packages.

If Windows shows a stale pinned taskbar icon, unpin the old shortcut,
launch Understudy from the new shortcut, and pin the running app again.
