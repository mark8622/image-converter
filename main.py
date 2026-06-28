import sys
import tkinter as tk
from tkinter import messagebox

try:
    from tkinterdnd2 import TkinterDnD
    HAS_DND = True
except ImportError:
    HAS_DND = False

from app import ImageBatchConverterApp

def main():
    root = None
    
    # tkinterdnd2가 설치된 경우 사용 시도
    if HAS_DND:
        try:
            root = TkinterDnD.Tk()
        except Exception as e:
            # Tcl/Tk 환경 문제 등으로 TkinterDnD가 실패하면 일반 tk.Tk로 Fallback
            print(f"TkinterDnD 초기화 실패 (일반 Tkinter로 Fallback): {str(e)}")
            root = tk.Tk()
    else:
        # 미설치 시 일반 tk.Tk 사용
        root = tk.Tk()
        
    try:
        # 메인 어플리케이션 구동
        app = ImageBatchConverterApp(root)
        root.mainloop()
    except Exception as e:
        # 예측 불가한 심각한 런타임 오류 방지 및 알림
        error_title = "런타임 에러"
        error_msg = f"애플리케이션 작동 중 예상치 못한 치명적 오류가 발생했습니다:\n{str(e)}"
        
        # 만약 tkinter 창이 떠있는 상태라면 messagebox 사용
        if root and root.winfo_exists():
            messagebox.showerror(error_title, error_msg)
        else:
            print(f"[{error_title}] {error_msg}")
            
if __name__ == "__main__":
    main()
