"""One command that says whether the things the owner relies on still hold.

    python -B prometheus/tests/run.py quick        about 2 minutes
    python -B prometheus/tests/run.py full         about 8 minutes
    options: --port N (default 8774)   --only name[,name]   --list

One line per check: PASS or FAIL, seconds, and what held (or the one fact that failed). Exits 0 only when every
check passed. It starts its own copy of the app on the spare port with a fresh --home in a temporary folder and stops
it again; it never touches port 8765. Plain Python, nothing to install; run it with the project's Python
(.venv/Scripts/python.exe in the repository folder or a folder above it), which has numpy, manifold3d and OCP."""
import atexit
import shutil
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness  # noqa: E402
import checks_app as app_checks  # noqa: E402
import checks_engine as engine_checks  # noqa: E402
import checks_window as window_checks  # noqa: E402
import checks_harden as harden_checks  # noqa: E402
import checks_comment as comment_checks  # noqa: E402
import checks_background as background_checks  # noqa: E402
import checks_quick as quick_checks  # noqa: E402
import checks_draft as draft_checks  # noqa: E402
import checks_merge as merge_checks  # noqa: E402
import checks_r4_app1 as app1_checks  # noqa: E402
import checks_r4_quick as r4_quick_checks  # noqa: E402
import checks_r4_engine as r4_engine_checks  # noqa: E402
import checks_r4_selfcheck as r4_selfcheck_checks  # noqa: E402
import checks_r4_app2 as r4_app2_checks  # noqa: E402
import checks_r4_setup as r4_setup_checks  # noqa: E402
import checks_r5_disk as r5_disk_checks  # noqa: E402
import checks_r5_app as r5_app_checks  # noqa: E402
import checks_r5_open as r5_open_checks  # noqa: E402

# (name, function, needs the app, in quick). Cheap ones first, so a broken window or app fails before the long judging.
CHECKS = [
    ('window-ids', window_checks.ids_exist, False, True),
    ('window-files', window_checks.files_exist, False, True),
    ('window-scripts', window_checks.scripts_parse, False, True),
    ('app-flow', app_checks.flow, True, True),
    ('app-refusals', app_checks.refusals, True, True),
    ('app-names-after-undo', app_checks.names_after_undo, True, True),
    ('app-restart-replay', app_checks.restart_replay, True, True),
    ('app-angled-pull', app_checks.angled_pull, True, True),
    ('app-long-build', background_checks.long_build, True, True),
    ('app-draft', draft_checks.app_draft, True, True),
    ('merge-piece-note', merge_checks.piece_note, True, True),
    ('doors-agree', app_checks.three_doors, True, True),
    ('doors-every-tool', app_checks.every_tool_callable, True, True),
    ('doors-refusal-has-do', app_checks.refusals_say_what_to_do, True, True),
    ('safety', app_checks.safety, True, True),
    ('safety-network-paths', harden_checks.network_paths, True, True),
    ('safety-request-paths', harden_checks.request_paths, False, True),
    ('safety-big-part', harden_checks.big_part, True, True),
    ('safety-hostile-sessions', harden_checks.hostile_sessions, True, True),
    ('safety-bridge', harden_checks.bridge_same_origin, True, True),
    ('safety-small-doors', harden_checks.small_doors, True, True),
    ('session-beside', harden_checks.session_beside, True, True),
    ('say-first-sentence', harden_checks.first_sentences, True, True),
    ('refusal-names', harden_checks.refused_names, True, True),
    ('order-in-answers', harden_checks.order_in_answers, True, True),
    ('direction-words', harden_checks.direction_words, True, True),
    ('comment-saved', comment_checks.comment, True, True),
    ('engine-official-halves', engine_checks.official_halves, False, True),
    ('engine-official-guess', engine_checks.official_guess, False, True),
    ('engine-hard-halves', engine_checks.hard_halves, False, True),
    ('engine-hard-guess', engine_checks.hard_guess, False, True),
    ('engine-wall-sliders', engine_checks.wall_sliders, False, True),
    ('engine-cavity-step', engine_checks.cavity_step, False, True),
    ('engine-names', engine_checks.names_hold, False, True),
    ('engine-ways-deferred', engine_checks.ways_deferred, False, True),
    ('quick-pull', quick_checks.pull, False, True),
    ('quick-caught', quick_checks.caught, False, True),
    ('quick-cold', quick_checks.cold, False, True),
    ('quick-meshes-card', quick_checks.meshes_and_card, False, True),
    ('quick-pictures', quick_checks.pictures, False, True),
    # round 4: app1
    ('app1-non-ascii', app1_checks.non_ascii, True, True),
    ('app1-odd-directions', app1_checks.odd_directions, True, True),
    ('app1-http-bodies', app1_checks.http_bodies, True, True),
    # round 4: quick
    ('r4-quick-scales', r4_quick_checks.scales, False, True),
    ('r4-quick-step-fast', r4_quick_checks.step_readers, False, True),
    ('r4-quick-step-solid', r4_quick_checks.step_solid, False, True),
    ('r4-quick-step-padding', r4_quick_checks.step_padding, False, False),
    ('r4-quick-step-fallback', r4_quick_checks.step_fallback, False, False),
    ('r4-quick-sphere', r4_quick_checks.sphere_faces, False, True),
    ('r4-quick-triangles', r4_quick_checks.triangle_inputs, False, True),
    ('r4-quick-timing', r4_quick_checks.draft_timing, False, True),
    ('r4-quick-grid-budget', r4_quick_checks.grid_and_budget, False, True),
    ('r4-quick-many-lumps', r4_quick_checks.many_lumps, False, False),
    ('r4-quick-contacts', r4_quick_checks.contact_meshes, False, True),
    ('r4-quick-mesh-output', r4_quick_checks.mesh_output, False, True),
    ('r4-quick-mesh-denied', r4_quick_checks.mesh_denied, False, True),
    ('r4-quick-mesh-cache', r4_quick_checks.mesh_cache, False, False),
    ('r4-quick-picture-bounds', r4_quick_checks.picture_bounds, False, False),
    ('r4-quick-picture-pull', r4_quick_checks.picture_pull, False, True),
    ('r4-quick-numbering', r4_quick_checks.numbering, False, True),
    # round 4: engine
    ('engine-r4-mesh', r4_engine_checks.mesh_rejection, False, True),
    ('engine-r4-scale', r4_engine_checks.pulls_and_scale, False, True),
    ('engine-r4-budget', r4_engine_checks.deadline_edges, False, True),
    ('engine-r4-late-frames', r4_engine_checks.late_frames, False, True),
    ('engine-r4-cancel', r4_engine_checks.cancel_during_finish, False, True),
    ('engine-r4-worker-pool', r4_engine_checks.worker_pool, False, True),
    ('engine-r4-faces-cache', r4_engine_checks.faces_cache, False, False),
    ('engine-r4-memo', r4_engine_checks.build_memo, False, True),
    ('engine-r4-face-distance', r4_engine_checks.chosen_distance, False, True),
    ('engine-r4-tilted', r4_engine_checks.tilted, False, False),
    ('engine-r4-worker-exit', r4_engine_checks.worker_exit, False, False),
    ('engine-r4-grazes', r4_engine_checks.grazes, False, True),
    ('engine-r4-rebuild', r4_engine_checks.decision_rebuilds, False, False),
    ('engine-r4-ways', r4_engine_checks.deferred_ways, False, False),
    ('engine-r4-facts', r4_engine_checks.measured_facts, False, True),
    # round 4: selfcheck
    ('selfcheck-stop-mid-build', r4_selfcheck_checks.stop_mid_build, True, False),
    # round 4: app2
    ('r4-app2-finite-directions', r4_app2_checks.finite_directions, False, True),
    # round 4: setup
    ('setup-release-agrees', r4_setup_checks.release_agrees, False, True),
    ('setup-feedback-non-ascii', r4_setup_checks.feedback_non_ascii, False, True),
    # round 5: disk
    ('r5-proved-on-disk', r5_disk_checks.proved_on_disk, True, False),
    # round 5: app
    ('r5-app-damaged-sessions', r5_app_checks.damaged_sessions, True, True),
    ('r5-app-window-waits', r5_app_checks.window_waits, True, True),
    ('r5-app-wrong-numbers', r5_app_checks.wrong_numbers, True, True),
    ('r5-app-minus-lump', r5_app_checks.minus_lump, True, True),
    ('r5-app-not-objects', r5_app_checks.not_objects, True, True),
    ('r5-app-comment-surrogate', r5_app_checks.comment_surrogate, False, True),
    ('r5-app-look-and-view', r5_app_checks.look_and_view, True, True),
    # round 5: open
    ('r5-open-one-parse', r5_open_checks.one_parse, False, True),
    ('r5-open-answer-first', r5_open_checks.answer_first, True, True),
]


def main(argv):
    if not argv or argv[0] not in ('quick', 'full', '--list'):
        print(__doc__)
        return 2
    if argv[0] == '--list':
        for name, _, _, quick in CHECKS:
            print(f'{name:<26} {"quick and full" if quick else "full only"}')
        return 0
    full = argv[0] == 'full'
    port, only = 8774, None
    rest = argv[1:]
    while rest:
        option = rest.pop(0)
        if option == '--port' and rest:
            port = int(rest.pop(0))
        elif option == '--only' and rest:
            only = set(rest.pop(0).split(','))
        else:
            print(f'unknown option {option}')
            return 2
    if port == 8765:
        print('Port 8765 is the owner\'s running app; the self-check will not use it.')
        return 2
    harness.PORT = port
    chosen = [c for c in CHECKS if (full or c[3]) and (only is None or c[0] in only)]
    if only and len(chosen) != len(only):
        print('unknown check name in --only; try --list')
        return 2

    app = harness.App(port)
    atexit.register(app.cleanup)
    ctx = dict(full=full, app=app, notes=[])
    rows = []
    started = time.perf_counter()
    print(f'prometheus self-check, {"full" if full else "quick"}, {len(chosen)} checks, app on port {port} (the owner\'s 8765 is never touched)')
    for name, function, needs_app, _ in chosen:
        began = time.perf_counter()
        try:
            if needs_app and app.process is None:
                app.start()
            detail, ok = function(ctx), True
        except harness.Fail as fail:
            detail, ok = str(fail), False
        except Exception as error:              # a crash in a check is a failure with its own fact
            last = traceback.extract_tb(error.__traceback__)[-1]
            detail, ok = f'crashed: {type(error).__name__}: {harness.short(str(error), 120)} ({Path(last.filename).name}:{last.lineno})', False
        seconds = time.perf_counter() - began
        rows.append((name, ok, seconds, detail))
        print(f'{"PASS" if ok else "FAIL"}  {name:<24} {seconds:6.1f} s  {detail}', flush=True)
    app.cleanup()
    for folder in harness.TEMP:
        shutil.rmtree(folder, ignore_errors=True)
    total = time.perf_counter() - started
    passed = sum(1 for r in rows if r[1])
    print('-' * 100)
    for note in ctx['notes']:
        print('note:', note)
    print(f'{"quick" if not full else "full"}: {passed}/{len(rows)} checks passed in {total:.1f} s'
          f'{"" if passed == len(rows) else "  FAILED: " + ", ".join(r[0] for r in rows if not r[1])}')
    print('(timings are noisy when other programs use this machine)')
    return 0 if passed == len(rows) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
