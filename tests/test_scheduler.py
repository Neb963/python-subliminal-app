import random

from subliminal.model import Scene, TextLayer, default_config
from subliminal.scheduler import Scheduler, SchedulerState


class FakeTimers:
    def __init__(self) -> None:
        self.next_id = 1
        self.callbacks: dict[int, object] = {}

    def add(self, _ms, callback):
        ident = self.next_id
        self.next_id += 1
        self.callbacks[ident] = callback
        return ident

    def remove(self, ident):
        self.callbacks.pop(ident, None)

    def fire_next(self):
        ident = sorted(self.callbacks)[0]
        callback = self.callbacks.pop(ident)
        return callback()


class FakePresenter:
    def __init__(self) -> None:
        self.calls = []
        self.done = None
        self.cancelled = 0

    def present(self, scene, frames, done):
        self.calls.append((scene, frames))
        self.done = done

    def cancel(self):
        self.cancelled += 1
        self.done = None

    def finish(self):
        done = self.done
        self.done = None
        assert done is not None
        done()


class FakeFrameBreakPresenter:
    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.done = None
        self.on_visible_ended = None
        self.cancelled = 0

    def present(
        self,
        scene,
        frames,
        done,
        *,
        break_frames: int = 0,
        keep_mapped: bool = False,
        on_visible_ended=None,
    ):
        self.calls.append({
            "scene": scene,
            "frames": frames,
            "break_frames": break_frames,
            "keep_mapped": keep_mapped,
        })
        self.done = done
        self.on_visible_ended = on_visible_ended

    def cancel(self):
        self.cancelled += 1
        self.done = None
        self.on_visible_ended = None

    def end_visible(self):
        cb = self.on_visible_ended
        self.on_visible_ended = None
        assert cb is not None
        cb()

    def finish(self):
        done = self.done
        self.done = None
        assert done is not None
        done()


def test_start_flash_frame_completion_break_cycle() -> None:
    cfg = default_config()
    cfg.schedule.visible_frames = 3
    timers = FakeTimers()
    presenter = FakePresenter()
    scheduler = Scheduler(
        lambda: cfg,
        presenter.present,
        presenter.cancel,
        timers.add,
        timers.remove,
        rng=random.Random(1),
    )
    scheduler.start()
    assert scheduler.state == SchedulerState.WAITING
    timers.fire_next()
    assert scheduler.state == SchedulerState.VISIBLE
    assert presenter.calls[-1][1] == 3
    assert not timers.callbacks
    presenter.finish()
    assert scheduler.state == SchedulerState.WAITING
    assert timers.callbacks


def test_random_avoids_immediate_repeat() -> None:
    cfg = default_config()
    cfg.scenes = [Scene(name="A", layers=[TextLayer()]), Scene(name="B", layers=[TextLayer()])]
    timers = FakeTimers()
    presenter = FakePresenter()
    scheduler = Scheduler(
        lambda: cfg,
        presenter.present,
        presenter.cancel,
        timers.add,
        timers.remove,
        rng=random.Random(0),
    )
    scheduler.start(immediate=True)
    first = presenter.calls[-1][0].id
    presenter.finish()
    timers.fire_next()
    assert presenter.calls[-1][0].id != first


def test_pause_cancels_active_frame_presentation() -> None:
    cfg = default_config()
    timers = FakeTimers()
    presenter = FakePresenter()
    scheduler = Scheduler(
        lambda: cfg,
        presenter.present,
        presenter.cancel,
        timers.add,
        timers.remove,
    )
    scheduler.start(immediate=True)
    assert scheduler.state == SchedulerState.VISIBLE
    scheduler.pause()
    assert scheduler.state == SchedulerState.PAUSED
    assert presenter.done is None


def test_test_flash_does_not_count_as_running_and_restores_stopped() -> None:
    cfg = default_config()
    timers = FakeTimers()
    presenter = FakePresenter()
    scheduler = Scheduler(
        lambda: cfg,
        presenter.present,
        presenter.cancel,
        timers.add,
        timers.remove,
    )
    assert scheduler.state == SchedulerState.STOPPED
    scheduler.test_flash()
    assert scheduler.state == SchedulerState.VISIBLE
    assert scheduler.testing is True
    assert scheduler.running is False

    # Timing/config reload during a test flash must not start continuous scheduling.
    scheduler.reload_config()
    assert scheduler.state == SchedulerState.VISIBLE
    assert scheduler.running is False
    assert not timers.callbacks

    presenter.finish()
    assert scheduler.testing is False
    assert scheduler.state == SchedulerState.STOPPED


def test_test_flash_restores_paused_when_triggered_from_paused() -> None:
    cfg = default_config()
    timers = FakeTimers()
    presenter = FakePresenter()
    scheduler = Scheduler(
        lambda: cfg,
        presenter.present,
        presenter.cancel,
        timers.add,
        timers.remove,
    )
    scheduler.start()
    scheduler.pause()
    assert scheduler.state == SchedulerState.PAUSED

    scheduler.test_flash()
    assert scheduler.running is False
    presenter.finish()
    assert scheduler.state == SchedulerState.PAUSED


def test_frame_break_mode_cycles_without_wall_clock_timer() -> None:
    cfg = default_config()
    cfg.schedule.visible_frames = 1
    cfg.schedule.break_unit = "frames"
    cfg.schedule.break_frames = 1
    cfg.scenes = [
        Scene(name="A", layers=[TextLayer()]),
        Scene(name="B", layers=[TextLayer()]),
    ]
    timers = FakeTimers()
    presenter = FakeFrameBreakPresenter()
    states: list[SchedulerState] = []
    scheduler = Scheduler(
        lambda: cfg,
        presenter.present,
        presenter.cancel,
        timers.add,
        timers.remove,
        on_state_changed=states.append,
        rng=random.Random(0),
    )

    scheduler.start()
    assert scheduler.state == SchedulerState.VISIBLE
    assert not timers.callbacks
    assert len(presenter.calls) == 1
    assert presenter.calls[-1]["frames"] == 1
    assert presenter.calls[-1]["break_frames"] == 1
    assert presenter.calls[-1]["keep_mapped"] is True

    first_scene_id = presenter.calls[-1]["scene"].id
    presenter.end_visible()
    assert scheduler.state == SchedulerState.WAITING
    assert not timers.callbacks

    presenter.finish()
    assert scheduler.state == SchedulerState.VISIBLE
    assert len(presenter.calls) == 2
    assert presenter.calls[-1]["scene"].id != first_scene_id
    assert not timers.callbacks


def test_frame_break_mode_pause_and_reload_to_seconds_cancel_presentation() -> None:
    cfg = default_config()
    cfg.schedule.break_unit = "frames"
    cfg.schedule.break_frames = 2
    timers = FakeTimers()
    presenter = FakeFrameBreakPresenter()
    scheduler = Scheduler(
        lambda: cfg,
        presenter.present,
        presenter.cancel,
        timers.add,
        timers.remove,
    )

    scheduler.start()
    stale_done = presenter.done
    stale_visible_ended = presenter.on_visible_ended
    assert stale_done is not None and stale_visible_ended is not None

    scheduler.pause()
    assert scheduler.state == SchedulerState.PAUSED
    assert presenter.done is None
    cancels_after_pause = presenter.cancelled

    # Stale callbacks from before pause must be ignored.
    stale_visible_ended()
    stale_done()
    assert scheduler.state == SchedulerState.PAUSED
    assert len(presenter.calls) == 1

    # Resuming and switching back to wall-clock seconds unmaps and schedules timer.
    scheduler.start()
    assert scheduler.state == SchedulerState.VISIBLE
    cfg.schedule.break_unit = "seconds"
    scheduler.reload_config()
    assert presenter.cancelled > cancels_after_pause
    assert scheduler.state == SchedulerState.WAITING
    assert timers.callbacks


def test_frame_break_mode_cancels_overlay_when_no_scenes_enabled() -> None:
    cfg = default_config()
    cfg.schedule.break_unit = "frames"
    cfg.schedule.break_frames = 1
    timers = FakeTimers()
    presenter = FakeFrameBreakPresenter()
    scheduler = Scheduler(
        lambda: cfg,
        presenter.present,
        presenter.cancel,
        timers.add,
        timers.remove,
    )

    scheduler.start()
    assert scheduler.state == SchedulerState.VISIBLE
    cancels_before = presenter.cancelled

    cfg.scenes[0].enabled = False
    presenter.finish()
    assert scheduler.state == SchedulerState.WAITING
    assert presenter.cancelled == cancels_before + 1
    assert timers.callbacks

    # Re-enabling a scene resumes frame-locked flashing on the next poll.
    cfg.scenes[0].enabled = True
    timers.fire_next()
    assert scheduler.state == SchedulerState.VISIBLE
    assert presenter.calls[-1]["keep_mapped"] is True


def test_frame_break_mode_test_flash_never_keeps_mapped() -> None:
    cfg = default_config()
    cfg.schedule.break_unit = "frames"
    cfg.schedule.break_frames = 1
    timers = FakeTimers()
    presenter = FakeFrameBreakPresenter()
    scheduler = Scheduler(
        lambda: cfg,
        presenter.present,
        presenter.cancel,
        timers.add,
        timers.remove,
    )

    scheduler.test_flash()
    assert scheduler.state == SchedulerState.VISIBLE
    assert presenter.calls[-1]["keep_mapped"] is False
    assert presenter.calls[-1]["break_frames"] == 0
    presenter.finish()
    assert scheduler.state == SchedulerState.STOPPED
