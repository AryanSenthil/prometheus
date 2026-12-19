# Job `resize`: the window goes black on resize or full screen (tester comment C-005)

Branch `build/resize`, from draft d843d57. Ports 8809 to 8810. Written as the work goes; every number below is from a
run made in this job, with what it covers beside it.

## The complaint

The tester: the window turned black when resized or made full screen, and stopped returning pictures (`picture`)
afterwards. The panels job saw the same once (`native-c.md`): shrinking a running window from 900 x 520 to 700 x 420
with `SetWindowPos` left the 3D view black while the panels kept drawing; starting at that size was fine.

## Plan

1. Build the exe as it is (draft d843d57) and reproduce: a test tool server on 8809 with `incoming` housing open, the
   window joined to it, sizes applied from a Python script through the Windows API (shrink, grow, maximize, minimize
   and restore), a `picture` after each, the share of black pixels in the 3D area counted.
2. Find the cause in the window, viewer, capture or main code (not in result, scene, overlay or the panels).
3. Fix it in `prometheus/native/` only; add a headless `--resize` flag so the check runs without a script.
4. Prove it: the same script on the fixed exe, pictures before and after in `prometheus/native/pictures/resize-*`,
   the picture tool answering after each size; the quick self-check on my port.

## Status

Started. Baseline exe built (`prometheus\native\build.bat`, exit 0).
