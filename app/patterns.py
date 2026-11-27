from abc import ABC, abstractmethod


# 1. FACTORY METHOD (Creational) - Notification Creation
class Notification(ABC):
    @abstractmethod
    def send(self, recipient: str, message: str) -> str:
        pass


class EmailNotification(Notification):
    def send(self, recipient: str, message: str) -> str:
        return f"[EMAIL] To {recipient}: {message}"


class SMSNotification(Notification):
    def send(self, recipient: str, message: str) -> str:
        return f"[SMS] To {recipient}: {message}"


class NotificationFactory:
    @staticmethod
    def create(channel: str) -> Notification:
        channels = {"email": EmailNotification, "sms": SMSNotification}
        cls = channels.get(channel.lower())
        if not cls:
            raise ValueError(f"Unsupported notification channel: {channel}")
        return cls()


# 2. OBSERVER (Behavioral) - Event Schedule Updates
class Observer(ABC):
    @abstractmethod
    def update(self, event_title: str, message: str, recipients: list[str]) -> None:
        pass


class NotificationObserver(Observer):
    def __init__(self, channel: str = "email"):
        self.channel = channel
        self.sent_logs: list[str] = []

    def set_channel(self, channel: str) -> None:
        NotificationFactory.create(channel)  # validate channel via Factory
        self.channel = channel.lower()

    def update(self, event_title: str, message: str, recipients: list[str]) -> None:
        notifier = NotificationFactory.create(self.channel)
        for user in recipients:
            log = notifier.send(user, f"{event_title} - {message}")
            self.sent_logs.append(log)


class EventManager:
    def __init__(self):
        self._observers: list[Observer] = []

    def attach(self, observer: Observer) -> None:
        self._observers.append(observer)

    def notify(self, event_title: str, message: str, recipients: list[str]) -> None:
        for obs in self._observers:
            obs.update(event_title, message, recipients)


# 3. ADAPTER (Structural) - External Payment Gateway
class PaymentProcessor(ABC):
    @abstractmethod
    def pay(self, user_id: int, amount: float) -> dict:
        pass


class MockExternalGateway:
    """Simulated 3rd-party SDK with an incompatible method signature."""
    def submit_tx(self, payer_ref: str, bdt_amount: float) -> tuple[bool, str]:
        if bdt_amount <= 0 or bdt_amount > 10000:
            return False, ""
        return True, f"TX-{payer_ref}-{int(bdt_amount)}"


class PaymentAdapter(PaymentProcessor):
    def __init__(self, gateway: MockExternalGateway):
        self.gateway = gateway

    def pay(self, user_id: int, amount: float) -> dict:
        ok, tx_id = self.gateway.submit_tx(f"RUET-{user_id}", amount)
        return {"success": ok, "tx_id": tx_id if ok else None}