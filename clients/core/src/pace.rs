//! Action pace (#14): how fast Freefall's own clicks and typing go out,
//! apart from how fast the model thinks.
//!
//! Normal is today's behaviour and adds nothing. Slow is for learning a
//! workflow by watching it: a pause before each line that posts input, and
//! typed text goes out a few characters at a time.
//!
//! What a pace never changes: the checks. The pause before a line is taken
//! without blocking (frames, Stop and takeover go on during it, like a
//! `wait`), and the target is re-checked after it, right before posting.
//! Between typed pieces the session asks the user monitor again, so Esc
//! twice or a takeover stops the line within one gap. A pace adds at most
//! [`MAX_ADDED`] to one command, so the command still ends well inside the
//! brain's 30 s wait for its result and a reviewed step is posted on the
//! screen it was approved on.
//!
//! There is no faster-than-Normal pace: Normal already posts every event of
//! a line back to back in Background mode. The waits left are for the app
//! (the model's `wait` lines, the brain's wait for the screen to change),
//! and a pace never shortens those.

use std::time::Duration;

use crate::lines::Line;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum Pace {
    /// Today's timing: nothing added.
    #[default]
    Normal,
    /// For learning: a pause before each step, typing you can follow.
    Slow,
}

/// The most a pace adds to one command (the pause before it plus the gaps
/// between typed pieces).
pub const MAX_ADDED: Duration = Duration::from_secs(8);
/// Slow: the pause before each line that posts input.
pub const SLOW_PAUSE: Duration = Duration::from_millis(900);
/// Slow: the gap between typed pieces.
pub const SLOW_TYPING_GAP: Duration = Duration::from_millis(60);

impl Pace {
    /// The client flag that selects this pace (`--pace-slow`), None for Normal.
    pub fn flag(self) -> Option<&'static str> {
        match self {
            Pace::Normal => None,
            Pace::Slow => Some("--pace-slow"),
        }
    }

    /// The pause before a line, once the line before it has run. Only lines
    /// that post input wait; a `release` never does (letting go is never
    /// held back), and neither does anything in a mode that posts nothing.
    pub fn before(self, line: &Line) -> Duration {
        if self == Pace::Normal || !line.posts_input() || matches!(line, Line::Release { .. } | Line::Wait { .. }) {
            return Duration::ZERO;
        }
        SLOW_PAUSE
    }

    /// Typed text in the pieces that go out one by one, and the gap between
    /// them. Normal: the whole text in one piece. Slow: one character per
    /// piece with [`SLOW_TYPING_GAP`] between them, or bigger pieces when
    /// that would add more than [`MAX_ADDED`] after the pause. CR LF stays
    /// in one piece (one Return).
    pub fn typing(self, text: &str) -> (Vec<String>, Duration) {
        if self == Pace::Normal || text.is_empty() {
            return (vec![text.to_string()], Duration::ZERO);
        }
        let mut units: Vec<String> = Vec::new();
        for ch in text.chars() {
            match units.last_mut() {
                Some(last) if ch == '\n' && last == "\r" => last.push(ch),
                _ => units.push(ch.to_string()),
            }
        }
        let gap = SLOW_TYPING_GAP;
        let budget = MAX_ADDED.saturating_sub(SLOW_PAUSE);
        let most = (budget.as_millis() / gap.as_millis()) as usize + 1;
        let size = units.len().div_ceil(most).max(1);
        let pieces = units.chunks(size).map(|c| c.concat()).collect();
        (pieces, gap)
    }

    /// What one line adds at most at this pace: the pause before it and the
    /// gaps between its typed pieces.
    pub fn added(self, line: &Line) -> Duration {
        let gaps = match line {
            Line::Type { text } => {
                let (pieces, gap) = self.typing(text);
                gap * (pieces.len().saturating_sub(1) as u32)
            }
            _ => Duration::ZERO,
        };
        self.before(line) + gaps
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::lines::parse;

    fn line(s: &str) -> Line {
        parse(s).unwrap()
    }

    #[test]
    fn normal_adds_nothing_anywhere() {
        for l in ["click 1 2", r#"type "hello""#, "press return", "press #3", "release all", "wait 500"] {
            assert_eq!(Pace::Normal.added(&line(l)), Duration::ZERO, "{l}");
        }
        assert_eq!(Pace::Normal.typing("hello"), (vec!["hello".to_string()], Duration::ZERO));
        assert_eq!(Pace::Normal.flag(), None);
        assert_eq!(Pace::Slow.flag(), Some("--pace-slow"));
    }

    #[test]
    fn slow_pauses_before_input_lines_only() {
        for l in ["click 1 2", r#"type "x""#, "press return", "press #3", "scroll 1 1 0 100", r#"open "Notepad""#] {
            assert_eq!(Pace::Slow.before(&line(l)), SLOW_PAUSE, "{l}");
        }
        for l in ["release all", "release shift", "wait 500", r#"say "hi""#, "done"] {
            assert_eq!(Pace::Slow.before(&line(l)), Duration::ZERO, "{l}");
        }
    }

    #[test]
    fn slow_types_one_character_at_a_time_and_keeps_crlf_together() {
        let (pieces, gap) = Pace::Slow.typing("ab\r\nc");
        assert_eq!(pieces, ["a", "b", "\r\n", "c"]);
        assert_eq!(gap, SLOW_TYPING_GAP);
        let (pieces, _) = Pace::Slow.typing("é😀");
        assert_eq!(pieces, ["é", "😀"], "a character is never split");
    }

    #[test]
    fn no_line_outlives_the_limit_at_any_pace() {
        for n in [1, 10, 100, 200, 1_000, 5_000] {
            let text = "x".repeat(n);
            let l = Line::Type { text: text.clone() };
            for pace in [Pace::Normal, Pace::Slow] {
                assert!(pace.added(&l) <= MAX_ADDED, "{pace:?} {n}: {:?}", pace.added(&l));
                let (pieces, _) = pace.typing(&text);
                assert_eq!(pieces.concat(), text, "nothing lost or added");
            }
        }
        // Short text: every character on its own.
        assert_eq!(Pace::Slow.typing(&"x".repeat(100)).0.len(), 100);
        // Long text: bigger pieces, still slower than Normal.
        let (pieces, _) = Pace::Slow.typing(&"x".repeat(1_000));
        assert!(pieces.len() > 1 && pieces.len() < 1_000);
    }

    /// Five steps under each pace on a simulated clock: the same events in
    /// the same order, distinct timings, and Slow is never faster.
    #[test]
    fn a_five_step_task_has_the_same_steps_and_different_timings() {
        let steps = ["click 10 10", r#"type "hello""#, "press return", "wait 200", "click 20 20"];
        let timeline = |pace: Pace| {
            let mut t = Duration::ZERO;
            let mut out = Vec::new();
            for s in steps {
                let l = line(s);
                t += pace.before(&l);
                if let Line::Wait { ms } = l {
                    t += Duration::from_millis(ms);
                }
                match &l {
                    Line::Type { text } => {
                        let (pieces, gap) = pace.typing(text);
                        for (i, p) in pieces.iter().enumerate() {
                            if i > 0 {
                                t += gap;
                            }
                            out.push((t, format!("type {p}")));
                        }
                    }
                    _ => out.push((t, s.to_string())),
                }
            }
            out
        };
        let (normal, slow) = (timeline(Pace::Normal), timeline(Pace::Slow));
        let what = |v: &[(Duration, String)]| v.iter().map(|(_, s)| s.clone()).collect::<String>();
        assert_eq!(what(&normal).replace("type ", ""), what(&slow).replace("type ", ""));
        assert_eq!(normal.last().unwrap().0, Duration::from_millis(200), "only the model's own wait");
        let slow_end = slow.last().unwrap().0;
        assert_eq!(slow_end, SLOW_PAUSE * 4 + SLOW_TYPING_GAP * 4 + Duration::from_millis(200));
    }
}
