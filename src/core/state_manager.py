import os
from typing import Optional

from src.core.atomic_io import atomic_write_json, backup_path_for, read_json_with_backup
from src.core.models import ShotStatus, Storyboard


class StateManager:
    def __init__(self, state_file_path: str = "output/pipeline_state.json"):
        self.state_file_path = state_file_path
        parent = os.path.dirname(state_file_path)
        if parent:
            os.makedirs(parent, exist_ok=True)

    def save_state(self, storyboard: Storyboard) -> None:
        """Lưu toàn bộ trạng thái storyboard vào file JSON nguyên tử (atomic + .bak)."""
        atomic_write_json(self.state_file_path, storyboard.model_dump(mode="json"))

    def load_state(self) -> Optional[Storyboard]:
        """Tải trạng thái đã checkpoint từ trước, tự phục hồi từ .bak nếu file chính hỏng."""
        bak_path = backup_path_for(self.state_file_path)
        if not os.path.exists(self.state_file_path) and not bak_path.exists():
            return None
        try:
            data = read_json_with_backup(self.state_file_path)
            return Storyboard.model_validate(data)
        except Exception as e:
            print(f"[Cảnh báo] Lỗi khi đọc file state: {e}")
            return None

    def update_shot_status(self, shot_id: str, status: ShotStatus, **kwargs) -> bool:
        """Cập nhật trạng thái và thuộc tính của 1 shot cụ thể."""
        storyboard = self.load_state()
        if not storyboard:
            return False

        updated = False
        for shot in storyboard.shots:
            if shot.shot_id == shot_id:
                shot.status = status
                for k, v in kwargs.items():
                    if hasattr(shot, k):
                        setattr(shot, k, v)
                updated = True
                break

        if updated:
            self.save_state(storyboard)
        return updated
