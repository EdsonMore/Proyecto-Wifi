import queue
import threading

from sqlalchemy import event
from sqlalchemy.orm import Session


class Broadcaster:
    def __init__(self) -> None:
        self._subscribers: set[queue.Queue] = set()
        self._lock = threading.Lock()

    def subscribe(self) -> queue.Queue:
        subscription: queue.Queue = queue.Queue(maxsize=100)
        with self._lock:
            self._subscribers.add(subscription)
        return subscription

    def unsubscribe(self, subscription: queue.Queue) -> None:
        with self._lock:
            self._subscribers.discard(subscription)

    def publish(self) -> None:
        with self._lock:
            subscribers = list(self._subscribers)
        for subscription in subscribers:
            try:
                subscription.put_nowait(1)
            except queue.Full:
                pass

    @staticmethod
    def drain(subscription: queue.Queue) -> None:
        while True:
            try:
                subscription.get_nowait()
            except queue.Empty:
                return


broadcaster = Broadcaster()


def _publish_after_commit(session: Session) -> None:
    broadcaster.publish()


event.listen(Session, "after_commit", _publish_after_commit)
