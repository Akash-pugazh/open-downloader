//! Single-owner queue. The caller owns persistence and process handles, and
//! reports worker exit only after the entire process tree has stopped.

pub const QUEUE_LIMIT: usize = 8;
pub const HISTORY_LIMIT: usize = 30;
const SPOTIFY_SLOTS: usize = 2;

/// The HTTP and legacy storage adapters represent this as 16 lowercase hex digits.
pub type JobId = u64;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Lane {
    Media,
    /// Canonical `kind/id` (case-sensitive ID), never a raw URL or query string.
    Spotify(String),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Status {
    Queued,
    Downloading,
    Pausing,
    Paused,
    Cancelling,
    Cancelled,
    Finished,
    Partial,
    Failed,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Action {
    Pause,
    Resume,
    Cancel,
    Retry,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Outcome {
    Finished,
    Partial,
    Failed,
}

impl Status {
    pub fn terminal(self) -> bool {
        matches!(
            self,
            Self::Finished | Self::Partial | Self::Failed | Self::Cancelled
        )
    }

    fn occupies_slot(self) -> bool {
        matches!(self, Self::Downloading | Self::Pausing | Self::Cancelling)
    }

    /// Also used by the UI to decide which controls to show.
    pub fn transition(self, action: Action) -> Option<Self> {
        use Action::*;
        use Status::*;
        match (self, action) {
            (Queued, Pause) => Some(Paused),
            (Downloading, Pause) => Some(Pausing),
            (Paused, Resume) | (Failed | Partial | Cancelled, Retry) => Some(Queued),
            (Queued | Paused, Cancel) => Some(Cancelled),
            (Downloading, Cancel) => Some(Cancelling),
            _ => None,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Job<T> {
    pub id: JobId,
    pub lane: Lane,
    pub status: Status,
    /// Validated request and display data; never a process handle.
    pub data: T,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum QueueError {
    InvalidBatch,
    DuplicateId,
    Full,
    Conflict,
}

/// Oldest first. The queue is small and bounded; order matters for both
/// scheduling and history eviction, so no secondary index is needed.
pub struct Queue<T> {
    jobs: Vec<Job<T>>,
}

impl<T> Default for Queue<T> {
    fn default() -> Self {
        Self { jobs: Vec::new() }
    }
}

impl<T> Queue<T> {
    pub fn jobs(&self) -> &[Job<T>] {
        &self.jobs
    }

    /// Restore already validated records without silently discarding live work.
    pub fn restore(mut jobs: Vec<Job<T>>) -> Result<Self, QueueError> {
        if jobs.len() > HISTORY_LIMIT {
            return Err(QueueError::Full);
        }
        for i in 0..jobs.len() {
            if jobs[..i].iter().any(|job| job.id == jobs[i].id) {
                return Err(QueueError::DuplicateId);
            }
            jobs[i].status = match jobs[i].status {
                Status::Cancelling => Status::Cancelled,
                status if status.terminal() => status,
                _ => Status::Paused,
            };
        }
        Ok(Self { jobs })
    }

    fn ready_count(&self) -> usize {
        self.jobs
            .iter()
            .filter(|job| job.status == Status::Queued)
            .count()
    }

    /// Accept or reject the entire submission before changing history.
    pub fn enqueue(
        &mut self,
        batch: Vec<(JobId, Lane, T)>,
        paused: bool,
    ) -> Result<(), QueueError> {
        if !(1..=QUEUE_LIMIT).contains(&batch.len())
            || batch
                .iter()
                .any(|(_, lane, _)| (*lane == Lane::Media) != (batch[0].1 == Lane::Media))
        {
            return Err(QueueError::InvalidBatch);
        }
        for (i, (id, _, _)) in batch.iter().enumerate() {
            if self.jobs.iter().any(|job| job.id == *id)
                || batch[..i].iter().any(|item| item.0 == *id)
            {
                return Err(QueueError::DuplicateId);
            }
        }
        let mut excess = (self.jobs.len() + batch.len()).saturating_sub(HISTORY_LIMIT);
        if (!paused && self.ready_count() + batch.len() > QUEUE_LIMIT)
            || excess > self.jobs.iter().filter(|job| job.status.terminal()).count()
        {
            return Err(QueueError::Full);
        }
        self.jobs.retain(|job| {
            if excess > 0 && job.status.terminal() {
                excess -= 1;
                false
            } else {
                true
            }
        });
        let status = if paused {
            Status::Paused
        } else {
            Status::Queued
        };
        self.jobs
            .extend(batch.into_iter().map(|(id, lane, data)| Job {
                id,
                lane,
                status,
                data,
            }));
        Ok(())
    }

    /// Reserve the slot before returning. Skip blocked collections rather than
    /// holding up unrelated work behind them.
    pub fn claim_next(&mut self) -> Option<&Job<T>> {
        let active = || self.jobs.iter().filter(|job| job.status.occupies_slot());
        let index = self.jobs.iter().position(|job| {
            job.status == Status::Queued
                && !active().any(|running| running.lane == job.lane)
                && (job.lane == Lane::Media
                    || active()
                        .filter(|running| running.lane != Lane::Media)
                        .count()
                        < SPOTIFY_SLOTS)
        })?;
        self.jobs[index].status = Status::Downloading;
        Some(&self.jobs[index])
    }

    pub fn control(&mut self, id: JobId, action: Action) -> Result<Status, QueueError> {
        let index = self
            .jobs
            .iter()
            .position(|job| job.id == id)
            .ok_or(QueueError::Conflict)?;
        let next = self.jobs[index]
            .status
            .transition(action)
            .ok_or(QueueError::Conflict)?;
        if next == Status::Queued && self.ready_count() >= QUEUE_LIMIT {
            return Err(QueueError::Full);
        }
        self.jobs[index].status = next;
        if next == Status::Queued {
            // A retry or resume goes behind existing queued work.
            self.jobs[index..].rotate_left(1);
        }
        Ok(next)
    }

    /// Keep a failed stop request actionable and keep its slot reserved.
    pub fn stop_failed(&mut self, id: JobId) -> Result<(), QueueError> {
        let job = self
            .jobs
            .iter_mut()
            .find(|job| job.id == id)
            .ok_or(QueueError::Conflict)?;
        if !matches!(job.status, Status::Pausing | Status::Cancelling) {
            return Err(QueueError::Conflict);
        }
        job.status = Status::Downloading;
        Ok(())
    }

    pub fn worker_exited(&mut self, id: JobId, outcome: Outcome) -> Result<Status, QueueError> {
        let job = self
            .jobs
            .iter_mut()
            .find(|job| job.id == id)
            .ok_or(QueueError::Conflict)?;
        job.status = match job.status {
            Status::Pausing => Status::Paused,
            Status::Cancelling => Status::Cancelled,
            Status::Downloading => match outcome {
                Outcome::Finished => Status::Finished,
                Outcome::Partial => Status::Partial,
                Outcome::Failed => Status::Failed,
            },
            _ => return Err(QueueError::Conflict),
        };
        Ok(job.status)
    }
}
