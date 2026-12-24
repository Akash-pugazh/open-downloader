use open_downloader_core::queue::{Action::*, JobId, Lane, Outcome, Queue, QueueError, Status::*};

fn media(id: JobId) -> (JobId, Lane, ()) {
    (id, Lane::Media, ())
}

fn collection(id: JobId, key: &str) -> (JobId, Lane, ()) {
    (id, Lane::Spotify(key.into()), ())
}

#[test]
fn skips_busy_collections_and_reserves_slots_until_exit() {
    let mut queue = Queue::default();
    queue
        .enqueue(
            vec![
                collection(1, "playlist/a"),
                collection(2, "playlist/a"),
                collection(3, "album/b"),
                collection(4, "album/c"),
            ],
            false,
        )
        .unwrap();
    queue.enqueue(vec![media(5), media(6)], false).unwrap();
    assert_eq!(queue.claim_next().unwrap().id, 1);
    assert_eq!(queue.control(1, Pause), Ok(Pausing));
    assert_eq!(queue.claim_next().unwrap().id, 3);
    assert_eq!(queue.claim_next().unwrap().id, 5);
    assert_eq!(queue.control(5, Cancel), Ok(Cancelling));
    assert!(queue.claim_next().is_none());
    assert_eq!(queue.worker_exited(1, Outcome::Failed), Ok(Paused));
    assert_eq!(queue.claim_next().unwrap().id, 2);
    assert_eq!(queue.worker_exited(5, Outcome::Finished), Ok(Cancelled));
    assert_eq!(queue.claim_next().unwrap().id, 6);
}

#[test]
fn invalid_batches_do_not_mutate_the_queue() {
    let mut queue = Queue::default();
    queue.enqueue(vec![media(1)], false).unwrap();
    assert_eq!(queue.enqueue(vec![], false), Err(QueueError::InvalidBatch));
    assert_eq!(
        queue.enqueue((2..=10).map(media).collect(), true),
        Err(QueueError::InvalidBatch)
    );
    assert_eq!(
        queue.enqueue(vec![media(2), collection(3, "track/a")], false),
        Err(QueueError::InvalidBatch)
    );
    assert_eq!(
        queue.enqueue(vec![media(2), media(1)], true),
        Err(QueueError::DuplicateId)
    );
    assert_eq!(
        queue.enqueue(vec![media(2), media(2)], false),
        Err(QueueError::DuplicateId)
    );
    assert_eq!(queue.jobs().len(), 1);
}

#[test]
fn ready_limit_does_not_count_paused_or_running_jobs() {
    let mut queue = Queue::default();
    queue.enqueue((1..=8).map(media).collect(), false).unwrap();
    queue.enqueue(vec![media(9)], true).unwrap();
    assert_eq!(queue.control(9, Resume), Err(QueueError::Full));
    assert_eq!(queue.claim_next().unwrap().id, 1);
    assert_eq!(
        queue.enqueue(vec![media(10), media(11)], false),
        Err(QueueError::Full)
    );
    assert_eq!(queue.control(9, Resume), Ok(Queued));
    assert_eq!(queue.jobs().len(), 9);
}

#[test]
fn eviction_is_atomic_and_only_removes_oldest_terminal_jobs() {
    let mut queue = Queue::default();
    for id in 1..=30 {
        queue.enqueue(vec![media(id)], true).unwrap();
    }
    queue.control(2, Cancel).unwrap();
    let before = queue.jobs().to_vec();
    assert_eq!(
        queue.enqueue(vec![media(31), media(32)], true),
        Err(QueueError::Full)
    );
    assert_eq!(queue.jobs(), before);
    queue.control(3, Cancel).unwrap();
    queue.enqueue(vec![media(31)], true).unwrap();
    assert_eq!(queue.jobs().len(), 30);
    assert_eq!(queue.jobs()[0].id, 1);
    assert_eq!(queue.jobs()[1].id, 3);
}

#[test]
fn resume_and_retry_keep_settings_but_go_to_the_back() {
    let mut queue = Queue::default();
    queue
        .enqueue(
            vec![
                (1, Lane::Media, "formats"),
                (2, Lane::Media, "video"),
                (3, Lane::Media, "opus"),
            ],
            false,
        )
        .unwrap();
    assert_eq!(queue.control(1, Retry), Err(QueueError::Conflict));
    assert_eq!(queue.control(2, Pause), Ok(Paused));
    assert_eq!(queue.control(2, Resume), Ok(Queued));
    assert_eq!(queue.claim_next().unwrap().id, 1);
    assert_eq!(queue.worker_exited(1, Outcome::Partial), Ok(Partial));
    assert_eq!(queue.control(1, Retry), Ok(Queued));
    let order: Vec<_> = queue.jobs().iter().map(|job| job.data).collect();
    assert_eq!(order, ["opus", "video", "formats"]);
}

#[test]
fn failed_stop_does_not_free_the_slot_or_overwrite_a_terminal_result() {
    let mut queue = Queue::default();
    queue.enqueue(vec![media(1), media(2)], false).unwrap();
    queue.claim_next().unwrap();
    assert_eq!(queue.control(1, Cancel), Ok(Cancelling));
    queue.stop_failed(1).unwrap();
    assert_eq!(queue.jobs()[0].status, Downloading);
    assert!(queue.claim_next().is_none());
    assert_eq!(queue.worker_exited(1, Outcome::Finished), Ok(Finished));
    assert_eq!(queue.stop_failed(1), Err(QueueError::Conflict));
    assert_eq!(queue.control(1, Retry), Err(QueueError::Conflict));
    assert_eq!(
        queue.worker_exited(1, Outcome::Failed),
        Err(QueueError::Conflict)
    );
}

#[test]
fn restart_never_starts_a_transfer_and_honors_pending_cancel() {
    let mut queue = Queue::default();
    queue.enqueue(vec![media(1), media(2)], false).unwrap();
    queue
        .enqueue(
            vec![collection(3, "album/b"), collection(4, "track/a")],
            false,
        )
        .unwrap();
    for _ in 0..3 {
        queue.claim_next().unwrap();
    }
    queue.control(3, Cancel).unwrap();
    queue.control(4, Pause).unwrap();
    queue.enqueue(vec![media(5)], true).unwrap();
    queue.control(5, Cancel).unwrap();
    let mut restored = Queue::restore(queue.jobs().to_vec()).unwrap();
    let statuses: Vec<_> = restored.jobs().iter().map(|job| job.status).collect();
    assert_eq!(statuses, [Paused, Paused, Cancelled, Paused, Cancelled]);
    assert!(restored.claim_next().is_none());
}
