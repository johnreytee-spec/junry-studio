class EngineError(Exception):
    def __init__(self, msg, retry=False):
        super().__init__(msg)
        self.retry = retry
