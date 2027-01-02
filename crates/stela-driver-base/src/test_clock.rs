//! Virtual time-stamp counter for test fixtures with synchronous peers.
//!
//! [`Clock`](crate::Clock) reads the real counter. A fixture calibrated at one
//! tick per microsecond turns a one-second transfer budget into a fraction of a
//! millisecond of real time, which preemption of the test thread between a
//! doorbell and the poll that observes its completion can consume, so a busy
//! host reports device timeouts its peer never caused. While a [`Guard`] lives
//! on a thread, each counter read there advances that thread's time by
//! [`STEP`] ticks instead: deadlines expire after a fixed number of driver
//! observations, independent of the host scheduler and of other test threads.
extern crate std;

use core::{cell::Cell, marker::PhantomData};

/// Ticks each virtual counter read advances: 100 µs at the fixtures' one tick
/// per microsecond, so a one-second budget spans 10 000 observations.
const STEP: u64 = 100;

#[derive(Clone, Copy)]
struct State {
    guards: usize,
    now: u64,
}

std::thread_local! {
    static STATE: Cell<State> = const { Cell::new(State { guards: 0, now: 0 }) };
}

/// Keeps this thread's [`Clock`](crate::Clock) virtual until dropped. Guards
/// nest; time never runs backwards across them.
pub struct Guard(PhantomData<*const ()>);

/// Make this thread's counter virtual, continuing from the real counter so
/// deadlines taken before the first guard keep their meaning.
pub fn virtualize() -> Guard {
    STATE.with(|state| {
        let mut current = state.get();
        if current.guards == 0 {
            current.now = current.now.max(raw_counter());
        }
        current.guards += 1;
        state.set(current);
    });
    Guard(PhantomData)
}

/// Advance an active fixture clock by a calibrated interval.
pub fn advance(clock: crate::Clock, microseconds: u64) {
    let ticks = clock
        .duration_ticks(microseconds)
        .expect("fixture interval fits its calibrated clock");
    STATE.with(|state| {
        let mut current = state.get();
        assert!(
            current.guards != 0,
            "advance requires a virtual clock guard"
        );
        current.now = current.now.wrapping_add(ticks);
        state.set(current);
    });
}

impl Drop for Guard {
    fn drop(&mut self) {
        STATE.with(|state| {
            let mut current = state.get();
            current.guards -= 1;
            state.set(current);
        });
    }
}

/// The advanced virtual counter, or `None` when no guard lives on this thread.
pub fn read() -> Option<u64> {
    STATE.with(|state| {
        let mut current = state.get();
        if current.guards == 0 {
            return None;
        }
        current.now = current.now.wrapping_add(STEP);
        state.set(current);
        Some(current.now)
    })
}

/// Raw observation for hosted test fixtures. This never supplies a production
/// non-x86 clock: the platform must install and calibrate its own counter.
#[cfg(target_arch = "x86_64")]
pub fn raw_counter() -> u64 {
    // SAFETY: RDTSC is unprivileged and has no memory effects.
    unsafe { core::arch::x86_64::_rdtsc() }
}

/// Hosted test-only monotonic nanoseconds. The origin is process-local.
#[cfg(not(target_arch = "x86_64"))]
pub fn raw_counter() -> u64 {
    use std::{sync::OnceLock, time::Instant};
    static ORIGIN: OnceLock<Instant> = OnceLock::new();
    let nanos = ORIGIN.get_or_init(Instant::now).elapsed().as_nanos();
    u64::try_from(nanos).unwrap_or(u64::MAX)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn virtual_fixture_counter_advances_and_nested_guards_keep_time() {
        let guard = virtualize();
        let first = read().unwrap();
        let inner = virtualize();
        let second = read().unwrap();
        assert_eq!(second.wrapping_sub(first), STEP);
        drop(inner);
        assert_eq!(read().unwrap().wrapping_sub(second), STEP);
        drop(guard);
        assert!(read().is_none());
    }

    #[cfg(not(target_arch = "x86_64"))]
    #[test]
    fn hosted_non_x86_raw_counter_is_monotonic_and_advances() {
        let before = raw_counter();
        std::thread::sleep(std::time::Duration::from_millis(2));
        assert!(raw_counter() > before);
    }
}
