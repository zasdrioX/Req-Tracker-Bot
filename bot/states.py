class UserStateManager:
    def __init__(self):
        self._states = {}

    def set_state(self, user_id: int, state: str):
        if user_id not in self._states:
            self._states[user_id] = {"state": None, "data": {}}
        self._states[user_id]["state"] = state

    def get_state(self, user_id: int):
        return self._states.get(user_id, {}).get("state")

    def update_data(self, user_id: int, **kwargs):
        if user_id not in self._states:
            self._states[user_id] = {"state": None, "data": {}}
        self._states[user_id]["data"].update(kwargs)

    def get_data(self, user_id: int):
        return self._states.get(user_id, {}).get("data", {})

    def clear(self, user_id: int):
        if user_id in self._states:
            del self._states[user_id]

state_mgr = UserStateManager()
