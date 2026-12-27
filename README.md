```diff
+  .-----------.                                       .-----------.
+  |     |     |          s0vie::sensor  v2.1          |     |     |
+  |   | | |   |          desktop sensor panel         |   | | |   |
+  | | | | | | |            windows 10 / 11            | | | | | | |
+  '-----------'                                       '-----------'
+     __|_|__                                             __|_|__   
```

by s0vie - https://s0vie.online/

```diff
@@ WHAT IT SHOWS @@
+ [ CPU ]          usage
- [ CPU ]          temp + power
- [ GPU ]          usage, temp, power, fan speed
+ [ RAM ]          usage, used / free
+ [ STORAGE ]      space left + live usage for every drive
+ [ CLOCK ]        a big one, flashes red at a time you pick
+ [ GRAPHS ]       the last 1 to 60 minutes, hover for exact numbers
! [ EXTRA ROWS ]   clock speeds, per-core bars, vram, fan %, fps
! [ NEOCITIES ]    your site's live view count
#
# green = works right away   orange = optional   red = needs afterburner
```

```diff
@@ DRIVE USAGE @@
# one bar, two things:   === space used   ### how busy it is right now
#
+ C:\  [###===================........]   light use
! M:\  [###############======.........]   working
- S:\  [##############################]   maxed out, flashes slowly
#
# same number task manager shows. hover a drive for the exact %.
```

```diff
@@ MAKE IT YOURS @@
+ [ WIDGET MODE ]  no window frame, just the tiles. any size, any corner
+ [ TILES ]        drag to reorder, or pull one out to float on its own
+ [ PALETTES ]     matrix, amber, ice, blood, vapor, mono
+ [ TRAY ]         hides in the tray, can start when you sign in
#
! Ctrl+M  widget mode        Ctrl+T      always on top
! F1      tips               Ctrl+wheel  zoom
```

```diff
@@ GET IT RUNNING @@
- 1. get msi afterburner + keep it open (temps, power and fans need it)
+ 2. run sensor_v2.exe, nothing else to install
#
! cpu temp says N/A?  turn on the cpu graphs in afterburner's settings
! antivirus warning?  it's an unsigned python exe, the source is all here
#
+ no telemetry. it only goes online for the neocities count, if it's on
```

```diff
!  .-------.                                               .-------.
!  |  | |  |               settings live in                |  | |  |
!  | || || |          %LOCALAPPDATA%\s0vie_sensor          | || || |
!  '-------'                                               '-------'
```
