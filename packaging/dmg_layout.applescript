-- Lay out the .dmg window: the app on the left, Applications on the right, at 128 points, over
-- the background from make_dmg_background.py. Finder saves this in the image's .DS_Store.
-- osascript packaging/dmg_layout.applescript /Volumes/<mounted read-write image>
on run argv
	set imageRoot to POSIX file (item 1 of argv) as alias
	tell application "Finder"
		tell item imageRoot
			open
			set current view of container window to icon view
			set toolbar visible of container window to false
			set statusbar visible of container window to false
			set pathbar visible of container window to false
			-- 540 x 360 points inside the window, plus its title bar
			set the bounds of container window to {200, 120, 740, 508}
			set opts to the icon view options of container window
			set arrangement of opts to not arranged
			set icon size of opts to 128
			set text size of opts to 12
			set background picture of opts to file ".background:background.tiff"
			set position of item "Audiobook Maker.app" of container window to {135, 165}
			set position of item "Applications" of container window to {405, 165}
			close
			open
			update without registering applications
			delay 2
			close
		end tell
	end tell
end run
