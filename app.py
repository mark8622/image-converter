import os
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
from PIL import Image, ImageTk

# TkinterDnD2 임포트 및 Fallback 처리
try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    HAS_DND = True
except ImportError:
    HAS_DND = False

from converter import convert_images

# 지원 이미지 확장자 정의
SUPPORTED_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.webp')

def format_size(size_in_bytes):
    """파일 바이트 용량을 가독성 좋은 문자열로 변환합니다."""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size_in_bytes < 1024.0:
            return f"{size_in_bytes:.2f} {unit}"
        size_in_bytes /= 1024.0
    return f"{size_in_bytes:.2f} TB"


class ImageBatchConverterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Image Batch Converter MVP")
        self.root.geometry("1000x700")
        self.root.minimum_size = (900, 650)
        
        # 기본 스타일 설정
        self.style = ttk.Style()
        self.style.theme_use("vista" if "vista" in self.style.theme_names() else "clam")
        
        # 변환 스레드 및 취소 이벤트 제어 변수
        self.conversion_thread = None
        self.cancel_event = threading.Event()
        self.last_dest_dir = None
        
        # 목록 관리용 파일 경로 원본 리스트 (중복 방지)
        self.file_paths = []
        
        # GUI 변수 초기화
        self.output_format_var = tk.StringVar(value="JPG")
        self.jpg_quality_var = tk.IntVar(value=90)
        self.webp_quality_var = tk.IntVar(value=80)
        self.webp_lossless_var = tk.BooleanVar(value=False)
        
        self.save_to_source_var = tk.BooleanVar(value=True)
        self.output_dir_var = tk.StringVar(value="")
        self.overwrite_var = tk.BooleanVar(value=False)
        
        self.prefix_var = tk.StringVar(value="")
        self.suffix_var = tk.StringVar(value="")
        
        self.resize_enable_var = tk.BooleanVar(value=False)
        self.resize_width_var = tk.StringVar(value="")
        self.resize_height_var = tk.StringVar(value="")
        self.keep_aspect_var = tk.BooleanVar(value=True)
        
        self.recursive_var = tk.BooleanVar(value=True)
        
        # 미리보기 참조 저장 변수 (가비지 컬렉터 방지)
        self.preview_image_ref = None
        
        # UI 레이아웃 빌드
        self.create_widgets()
        
        # 드래그앤드롭 이벤트 등록 (지원하는 경우)
        if HAS_DND:
            self.root.drop_target_register(DND_FILES)
            self.root.dnd_bind('<<Drop>>', self.handle_drop)
            
        # 초기 상태 셋업
        self.toggle_output_options()
        self.toggle_resize_options()
        self.toggle_output_dir_state()
        
    def create_widgets(self):
        # 전체 레이아웃 분할을 위한 메인 프레임
        main_pane = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        main_pane.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # 좌측 패널: 파일 관리 및 목록
        left_panel = ttk.Frame(main_pane)
        main_pane.add(left_panel, weight=3)
        
        # 우측 패널: 미리보기 및 세부 옵션
        right_panel = ttk.Frame(main_pane)
        main_pane.add(right_panel, weight=2)
        
        # --- [좌측 패널 구조] ---
        # 1. 파일/폴더 추가 버튼부
        btn_frame = ttk.LabelFrame(left_panel, text="파일 목록 관리")
        btn_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(btn_frame, text="파일 추가", command=self.add_files).pack(side=tk.LEFT, padx=5, pady=5)
        ttk.Button(btn_frame, text="폴더 추가", command=self.add_folder).pack(side=tk.LEFT, padx=5, pady=5)
        
        # 하위 폴더 포함 옵션
        ttk.Checkbutton(btn_frame, text="하위 폴더 포함", variable=self.recursive_var).pack(side=tk.LEFT, padx=10, pady=5)
        
        ttk.Button(btn_frame, text="선택 삭제", command=self.delete_selected).pack(side=tk.RIGHT, padx=5, pady=5)
        ttk.Button(btn_frame, text="전체 비우기", command=self.clear_all_files).pack(side=tk.RIGHT, padx=5, pady=5)
        
        # 2. 파일 목록 리스트박스 및 드래그앤드롭 안내
        list_frame = ttk.Frame(left_panel)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 안내 문구 (드래그앤드롭 지원 여부에 따라 표시 변경)
        dnd_text = "이곳에 이미지 파일이나 폴더를 드래그 앤 드롭하세요." if HAS_DND else "아래 목록에 변환 대상 파일이 표시됩니다."
        self.dnd_lbl = ttk.Label(list_frame, text=dnd_text, font=("Malgun Gothic", 9, "italic"), anchor=tk.CENTER, foreground="gray")
        self.dnd_lbl.pack(fill=tk.X, pady=2)
        
        self.file_listbox = tk.Listbox(list_frame, selectmode=tk.EXTENDED, font=("Malgun Gothic", 9))
        self.file_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.file_listbox.bind('<<ListboxSelect>>', self.show_preview_on_select)
        
        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.file_listbox.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.file_listbox.config(yscrollcommand=scrollbar.set)
        
        # 대상 파일 정보 하단바
        self.status_lbl = ttk.Label(left_panel, text="선택된 파일: 0개")
        self.status_lbl.pack(anchor=tk.W, padx=5, pady=2)
        
        # --- [우측 패널 구조] ---
        # 1. 썸네일 미리보기 영역
        preview_frame = ttk.LabelFrame(right_panel, text="이미지 미리보기")
        preview_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 썸네일 캔버스/레이블
        self.preview_canvas_label = ttk.Label(preview_frame, text="목록에서 이미지 선택 시\n미리보기가 표시됩니다.", anchor=tk.CENTER, justify=tk.CENTER)
        self.preview_canvas_label.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # 이미지 메타데이터
        self.metadata_lbl = ttk.Label(preview_frame, text="- 파일명: -\n- 포맷: -\n- 크기: -\n- 용량: -", justify=tk.LEFT, font=("Malgun Gothic", 9))
        self.metadata_lbl.pack(fill=tk.X, padx=10, pady=5)
        
        # 2. 변환 옵션 영역
        options_frame = ttk.LabelFrame(right_panel, text="변환 옵션")
        options_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # (A) 포맷 선택
        fmt_frame = ttk.Frame(options_frame)
        fmt_frame.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(fmt_frame, text="출력 포맷:").pack(side=tk.LEFT, padx=5)
        self.format_combo = ttk.Combobox(fmt_frame, textvariable=self.output_format_var, values=["JPG", "PNG", "WebP"], state="readonly", width=10)
        self.format_combo.pack(side=tk.LEFT, padx=5)
        self.format_combo.bind("<<ComboboxSelected>>", lambda e: self.toggle_output_options())
        
        # WebP 무손실 체크박스
        self.lossless_chk = ttk.Checkbutton(fmt_frame, text="WebP 무손실 (Lossless)", variable=self.webp_lossless_var, command=self.toggle_output_options)
        self.lossless_chk.pack(side=tk.LEFT, padx=15)
        
        # (B) 품질 슬라이더 영역
        self.quality_frame = ttk.Frame(options_frame)
        self.quality_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # JPG 품질 슬라이더
        self.jpg_lbl = ttk.Label(self.quality_frame, text="JPG 품질 (1-100): 90")
        self.jpg_lbl.grid(row=0, column=0, sticky=tk.W, padx=5)
        self.jpg_slider = ttk.Scale(self.quality_frame, from_=1, to=100, variable=self.jpg_quality_var, orient=tk.HORIZONTAL, command=self.update_jpg_label)
        self.jpg_slider.grid(row=0, column=1, sticky=tk.EW, padx=5)
        
        # WebP 품질 슬라이더
        self.webp_lbl = ttk.Label(self.quality_frame, text="WebP 품질 (1-100): 80")
        self.webp_lbl.grid(row=1, column=0, sticky=tk.W, padx=5)
        self.webp_slider = ttk.Scale(self.quality_frame, from_=1, to=100, variable=self.webp_quality_var, orient=tk.HORIZONTAL, command=self.update_webp_label)
        self.webp_slider.grid(row=1, column=1, sticky=tk.EW, padx=5)
        
        self.quality_frame.columnconfigure(1, weight=1)
        
        # (C) 리사이즈 옵션
        resize_frame = ttk.Frame(options_frame)
        resize_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.resize_chk = ttk.Checkbutton(resize_frame, text="간단 리사이즈 사용", variable=self.resize_enable_var, command=self.toggle_resize_options)
        self.resize_chk.grid(row=0, column=0, columnspan=3, sticky=tk.W, padx=5)
        
        self.lbl_w = ttk.Label(resize_frame, text="가로:")
        self.lbl_w.grid(row=1, column=0, padx=5, pady=2)
        self.entry_w = ttk.Entry(resize_frame, textvariable=self.resize_width_var, width=8)
        self.entry_w.grid(row=1, column=1, padx=2, pady=2)
        
        self.lbl_h = ttk.Label(resize_frame, text="세로:")
        self.lbl_h.grid(row=1, column=2, padx=5, pady=2)
        self.entry_h = ttk.Entry(resize_frame, textvariable=self.resize_height_var, width=8)
        self.entry_h.grid(row=1, column=3, padx=2, pady=2)
        
        self.aspect_chk = ttk.Checkbutton(resize_frame, text="비율 유지", variable=self.keep_aspect_var)
        self.aspect_chk.grid(row=1, column=4, padx=15, pady=2)
        
        # (D) 접두사 / 접미사 옵션
        naming_frame = ttk.Frame(options_frame)
        naming_frame.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Label(naming_frame, text="파일명 접두사:").grid(row=0, column=0, padx=5, pady=2, sticky=tk.W)
        ttk.Entry(naming_frame, textvariable=self.prefix_var, width=12).grid(row=0, column=1, padx=5, pady=2, sticky=tk.W)
        
        ttk.Label(naming_frame, text="접미사:").grid(row=0, column=2, padx=5, pady=2, sticky=tk.W)
        ttk.Entry(naming_frame, textvariable=self.suffix_var, width=12).grid(row=0, column=3, padx=5, pady=2, sticky=tk.W)
        
        # 3. 저장 설정 영역
        save_frame = ttk.LabelFrame(right_panel, text="저장 설정")
        save_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # 저장 위치 라디오 버튼
        self.radio_src = ttk.Radiobutton(save_frame, text="원래 파일이 속한 폴더에 저장", variable=self.save_to_source_var, value=True, command=self.toggle_output_dir_state)
        self.radio_src.grid(row=0, column=0, columnspan=3, sticky=tk.W, padx=5, pady=2)
        
        self.radio_dest = ttk.Radiobutton(save_frame, text="별도 출력 폴더 지정:", variable=self.save_to_source_var, value=False, command=self.toggle_output_dir_state)
        self.radio_dest.grid(row=1, column=0, columnspan=3, sticky=tk.W, padx=5, pady=2)
        
        self.entry_dir = ttk.Entry(save_frame, textvariable=self.output_dir_var)
        self.entry_dir.grid(row=2, column=0, columnspan=2, sticky=tk.EW, padx=25, pady=2)
        self.btn_browse = ttk.Button(save_frame, text="찾아보기...", command=self.browse_output_dir, width=10)
        self.btn_browse.grid(row=2, column=2, padx=5, pady=2, sticky=tk.E)
        
        save_frame.columnconfigure(0, weight=1)
        save_frame.columnconfigure(1, weight=1)
        
        # 덮어쓰기 여부
        self.overwrite_chk = ttk.Checkbutton(save_frame, text="기존 파일 덮어쓰기 허용 (주의)", variable=self.overwrite_var)
        self.overwrite_chk.grid(row=3, column=0, columnspan=3, sticky=tk.W, padx=5, pady=5)
        
        # --- [하단 진행 제어부] ---
        control_frame = ttk.Frame(self.root)
        control_frame.pack(fill=tk.X, padx=10, pady=5)
        
        # 프로그레스바 및 정보 표시
        self.progress_bar = ttk.Progressbar(control_frame, orient=tk.HORIZONTAL, mode='determinate')
        self.progress_bar.pack(fill=tk.X, pady=5)
        
        info_row = ttk.Frame(control_frame)
        info_row.pack(fill=tk.X)
        
        self.progress_lbl = ttk.Label(info_row, text="대기 중...", font=("Malgun Gothic", 9))
        self.progress_lbl.pack(side=tk.LEFT)
        
        # 컨트롤 버튼
        self.btn_start = ttk.Button(info_row, text="변환 시작", command=self.start_conversion, width=12)
        self.btn_start.pack(side=tk.RIGHT, padx=5)
        
        self.btn_cancel = ttk.Button(info_row, text="작업 취소", command=self.cancel_conversion, state=tk.DISABLED, width=12)
        self.btn_cancel.pack(side=tk.RIGHT, padx=5)
        
        self.btn_open_folder = ttk.Button(info_row, text="출력 폴더 열기", command=self.open_output_folder, state=tk.DISABLED, width=14)
        self.btn_open_folder.pack(side=tk.RIGHT, padx=5)
        
    # --- UI 제어 도우미 함수들 ---
    def update_jpg_label(self, val):
        self.jpg_lbl.config(text=f"JPG 품질 (1-100): {int(float(val))}")
        
    def update_webp_label(self, val):
        self.webp_lbl.config(text=f"WebP 품질 (1-100): {int(float(val))}")
        
    def toggle_output_options(self):
        """출력 포맷 선택에 따라 품질 관련 항목 활성화/비활성화"""
        fmt = self.output_format_var.get()
        if fmt == "JPG":
            self.jpg_slider.config(state=tk.NORMAL)
            self.webp_slider.config(state=tk.DISABLED)
            self.lossless_chk.config(state=tk.DISABLED)
        elif fmt == "WebP":
            if self.webp_lossless_var.get():
                self.webp_slider.config(state=tk.DISABLED)
            else:
                self.webp_slider.config(state=tk.NORMAL)
            self.lossless_chk.config(state=tk.NORMAL)
            self.jpg_slider.config(state=tk.DISABLED)
        elif fmt == "PNG":
            self.jpg_slider.config(state=tk.DISABLED)
            self.webp_slider.config(state=tk.DISABLED)
            self.lossless_chk.config(state=tk.DISABLED)
            
    def toggle_resize_options(self):
        """리사이즈 활성화 시에만 입력 필드 및 비율 유지 체크박스 활성화"""
        enabled = self.resize_enable_var.get()
        state = tk.NORMAL if enabled else tk.DISABLED
        self.entry_w.config(state=state)
        self.entry_h.config(state=state)
        self.aspect_chk.config(state=state)
        
    def toggle_output_dir_state(self):
        """저장 위치 라디오버튼에 따라 경로 찾기 버튼과 에디트 활성/비활성"""
        save_to_src = self.save_to_source_var.get()
        state = tk.DISABLED if save_to_src else tk.NORMAL
        self.entry_dir.config(state=state)
        self.btn_browse.config(state=state)
        
    def browse_output_dir(self):
        dir_selected = filedialog.askdirectory()
        if dir_selected:
            self.output_dir_var.set(dir_selected)
            
    # --- 파일 목록 관리 관련 기능 ---
    def parse_dropped_files(self, data_str):
        """
        드롭된 파일 문자열 파싱. 공백/중괄호 처리.
        """
        # Tkinter splitlist 메서드가 이를 지원하므로 활용
        try:
            return self.root.splitlist(data_str)
        except Exception:
            # 수동 파싱 Fallback
            import re
            paths = re.findall(r'\{([^}]+)\}', data_str)
            remainder = re.sub(r'\{[^}]+\}', '', data_str)
            for p in remainder.split():
                if p:
                    paths.append(p)
            return paths

    def add_files(self):
        files = filedialog.askopenfilenames(
            title="이미지 파일 추가",
            filetypes=[("Image Files", "*.png *.jpg *.jpeg *.webp"), ("All Files", "*.*")]
        )
        if files:
            self.append_files_to_list(files)
            
    def add_folder(self):
        folder = filedialog.askdirectory(title="폴더 추가")
        if folder:
            self.append_files_to_list([folder])
            
    def append_files_to_list(self, paths):
        """파일 또는 폴더 경로 목록을 스캔하여 리스트박스에 안전하게 삽입합니다."""
        added_count = 0
        recursive = self.recursive_var.get()
        
        for path in paths:
            # os.path.normpath 처리로 OS 포맷 통일
            normalized_path = os.path.normpath(path)
            
            if os.path.isdir(normalized_path):
                # 폴더인 경우 스캔
                for root_dir, dirs, files in os.walk(normalized_path):
                    for file in files:
                        ext = os.path.splitext(file)[1].lower()
                        if ext in SUPPORTED_EXTENSIONS:
                            file_p = os.path.join(root_dir, file)
                            norm_file_p = os.path.normpath(file_p)
                            if norm_file_p not in self.file_paths:
                                self.file_paths.append(norm_file_p)
                                self.file_listbox.insert(tk.END, norm_file_p)
                                added_count += 1
                    if not recursive:
                        # 하위 폴더 미포함 시 break하여 root_dir만 검사하고 스캔 중단
                        break
            else:
                # 단일 파일인 경우
                ext = os.path.splitext(normalized_path)[1].lower()
                if ext in SUPPORTED_EXTENSIONS:
                    if normalized_path not in self.file_paths:
                        self.file_paths.append(normalized_path)
                        self.file_listbox.insert(tk.END, normalized_path)
                        added_count += 1
                        
        self.update_list_status()
        
    def delete_selected(self):
        selected_indices = list(self.file_listbox.curselection())
        # 역순으로 삭제해야 인덱스 꼬임 방지
        for idx in reversed(selected_indices):
            del self.file_paths[idx]
            self.file_listbox.delete(idx)
        self.update_list_status()
        self.clear_preview()
        
    def clear_all_files(self):
        self.file_paths.clear()
        self.file_listbox.delete(0, tk.END)
        self.update_list_status()
        self.clear_preview()
        
    def update_list_status(self):
        count = len(self.file_paths)
        self.status_lbl.config(text=f"선택된 파일: {count}개")
        
    def handle_drop(self, event):
        """드래그앤드롭 이벤트 핸들러"""
        if event.data:
            files = self.parse_dropped_files(event.data)
            self.append_files_to_list(files)
            
    # --- 미리보기 이미지 출력 ---
    def show_preview_on_select(self, event):
        selected_indices = self.file_listbox.curselection()
        if not selected_indices:
            return
            
        selected_idx = selected_indices[0]
        file_path = self.file_paths[selected_idx]
        
        if not os.path.exists(file_path):
            self.metadata_lbl.config(text="존재하지 않는 파일입니다.")
            return
            
        # 메타데이터 수집
        file_size = os.path.getsize(file_path)
        formatted_sz = format_size(file_size)
        file_name = os.path.basename(file_path)
        
        try:
            with Image.open(file_path) as img:
                w, h = img.size
                fmt = img.format
                
                # 썸네일 이미지 크기 계산 (최대 250x250)
                thumb_img = img.copy()
                thumb_img.thumbnail((250, 250))
                
                # PhotoImage 생성
                photo = ImageTk.PhotoImage(thumb_img)
                self.preview_image_ref = photo # GC 방지
                
                self.preview_canvas_label.config(image=photo, text="")
                
                # 메타데이터 레이블 갱신
                self.metadata_lbl.config(
                    text=f"- 파일명: {file_name}\n"
                         f"- 포맷: {fmt}\n"
                         f"- 크기: {w}x{h}\n"
                         f"- 용량: {formatted_sz}"
                )
        except Exception as e:
            self.preview_canvas_label.config(image="", text="미리보기를 불러올 수 없습니다.")
            self.metadata_lbl.config(
                text=f"- 파일명: {file_name}\n"
                     f"- 포맷: 알 수 없음\n"
                     f"- 크기: 알 수 없음\n"
                     f"- 용량: {formatted_sz}\n"
                     f"에러: {str(e)}"
            )
            
    def clear_preview(self):
        self.preview_canvas_label.config(image="", text="목록에서 이미지 선택 시\n미리보기가 표시됩니다.")
        self.metadata_lbl.config(text="- 파일명: -\n- 포맷: -\n- 크기: -\n- 용량: -")
        self.preview_image_ref = None
        
    # --- 변환 프로세스 및 비동기 처리 ---
    def start_conversion(self):
        if not self.file_paths:
            messagebox.showwarning("경고", "변환할 파일이 목록에 없습니다.")
            return
            
        # 옵션 유효성 검증
        if not self.save_to_source_var.get() and not self.output_dir_var.get():
            messagebox.showwarning("경고", "별도 출력 폴더를 지정해 주세요.")
            return
            
        if self.resize_enable_var.get():
            w_str = self.resize_width_var.get().strip()
            h_str = self.resize_height_var.get().strip()
            
            if not w_str and not h_str:
                messagebox.showwarning("경고", "리사이즈 옵션을 사용하려면 가로 또는 세로 크기를 입력하세요.")
                return
                
            try:
                if w_str:
                    int(w_str)
                if h_str:
                    int(h_str)
            except ValueError:
                messagebox.showwarning("경고", "리사이즈 크기는 숫자 정수형으로 입력해야 합니다.")
                return
                
        # UI 상태 변환 중으로 설정
        self.toggle_ui_state(processing=True)
        self.cancel_event.clear()
        
        # 백그라운드 스레드에서 이미지 변환 실행
        # 인자 조립
        conversion_args = {
            'file_paths': self.file_paths.copy(),
            'output_format': self.output_format_var.get(),
            'quality': self.jpg_quality_var.get() if self.output_format_var.get() == "JPG" else self.webp_quality_var.get(),
            'lossless': self.webp_lossless_var.get(),
            'save_to_source_dir': self.save_to_source_var.get(),
            'output_dir': self.output_dir_var.get(),
            'overwrite': self.overwrite_var.get(),
            'prefix': self.prefix_var.get(),
            'suffix': self.suffix_var.get(),
            'resize_width': self.resize_width_var.get().strip() or None,
            'resize_height': self.resize_height_var.get().strip() or None,
            'keep_aspect_ratio': self.keep_aspect_var.get(),
            'progress_callback': self.on_progress,
            'cancel_event': self.cancel_event
        }
        
        self.conversion_thread = threading.Thread(
            target=self.run_conversion_thread,
            args=(conversion_args,),
            daemon=True
        )
        self.conversion_thread.start()
        
    def run_conversion_thread(self, args):
        try:
            report = convert_images(**args)
            # 메인 GUI 스레드에 작업 종료 알림 및 리포트 전달
            self.root.after(0, self.on_conversion_finished, report)
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("오류", f"변환 중 중명할 수 없는 내부 에러가 발생했습니다:\n{str(e)}"))
            self.root.after(0, self.toggle_ui_state, False)
            
    def cancel_conversion(self):
        if messagebox.askyesno("취소", "정말 이미지 변환 작업을 취소하시겠습니까?"):
            self.cancel_event.set()
            self.progress_lbl.config(text="작업을 취소하는 중...")
            self.btn_cancel.config(state=tk.DISABLED)
            
    def on_progress(self, current, total, file_name):
        """
        백그라운드 스레드에서 호출하는 진행도 보고 콜백.
        UI 스레드로 post하기 위해 after() 사용.
        """
        def update_ui():
            self.progress_bar.config(maximum=total, value=current)
            if current == total:
                self.progress_lbl.config(text="작업 완료!")
            else:
                short_name = os.path.basename(file_name)
                self.progress_lbl.config(text=f"진행 중: {current}/{total} - {short_name}")
                
        self.root.after(0, update_ui)
        
    def on_conversion_finished(self, report):
        self.toggle_ui_state(processing=False)
        self.last_dest_dir = report.get('last_dest_dir')
        
        if self.last_dest_dir and os.path.exists(self.last_dest_dir):
            self.btn_open_folder.config(state=tk.NORMAL)
            
        # 리포트 다이얼로그 생성
        self.show_report_dialog(report)
        
    def toggle_ui_state(self, processing):
        """변환 중 또는 변환 대기 시의 버튼/컨트롤 위젯 제어"""
        state = tk.DISABLED if processing else tk.NORMAL
        
        self.btn_start.config(state=state)
        self.btn_cancel.config(state=tk.NORMAL if processing else tk.DISABLED)
        
        # 변환 중에는 파일 목록 편집이나 중요 옵션 편집 잠금
        self.format_combo.config(state="readonly" if not processing else tk.DISABLED)
        self.radio_src.config(state=state)
        self.radio_dest.config(state=state)
        self.overwrite_chk.config(state=state)
        self.resize_chk.config(state=state)
        self.aspect_chk.config(state=state)
        
        # 목록 관리 버튼들도 잠금
        self.btn_browse.config(state=tk.DISABLED if processing else (tk.NORMAL if not self.save_to_source_var.get() else tk.DISABLED))
        
    def open_output_folder(self):
        if self.last_dest_dir and os.path.exists(self.last_dest_dir):
            try:
                os.startfile(self.last_dest_dir)
            except Exception as e:
                messagebox.showerror("오류", f"폴더를 열 수 없습니다:\n{str(e)}")
        else:
            messagebox.showwarning("경고", "출력 폴더가 존재하지 않거나 찾을 수 없습니다.")
            
    def show_report_dialog(self, report):
        title = "작업 취소됨" if report['cancelled'] else "변환 완료"
        
        orig_total = format_size(report['original_total_size'])
        conv_total = format_size(report['converted_total_size'])
        rate = report['size_change_rate']
        
        report_win = tk.Toplevel(self.root)
        report_win.title(title)
        report_win.geometry("550x450")
        report_win.minsize(450, 350)
        report_win.transient(self.root)
        report_win.grab_set()
        
        # 내용 구성
        content_frame = ttk.Frame(report_win, padding=15)
        content_frame.pack(fill=tk.BOTH, expand=True)
        
        header_text = "⚠️ 이미지 변환이 사용자에 의해 중단되었습니다." if report['cancelled'] else "🎉 이미지 변환이 모두 완료되었습니다!"
        ttk.Label(content_frame, text=header_text, font=("Malgun Gothic", 12, "bold")).pack(anchor=tk.W, pady=(0, 10))
        
        # 요약 통계 테이블 형식으로 표시
        summary_frame = ttk.Frame(content_frame, padding=5)
        summary_frame.pack(fill=tk.X, pady=5)
        
        stats = [
            ("성공한 파일 개수", f"{report['success_count']} 개"),
            ("실패한 파일 개수", f"{report['failure_count']} 개"),
            ("원본 총 용량", orig_total),
            ("변환 후 총 용량", conv_total),
            ("용량 변화율", f"{rate:+.2f}%")
        ]
        
        for idx, (label, val) in enumerate(stats):
            lbl_w = ttk.Label(summary_frame, text=label, font=("Malgun Gothic", 9, "bold"))
            lbl_w.grid(row=idx, column=0, sticky=tk.W, padx=10, pady=2)
            
            val_w = ttk.Label(summary_frame, text=val, font=("Malgun Gothic", 9))
            val_w.grid(row=idx, column=1, sticky=tk.W, padx=10, pady=2)
            
        # 실패 에러 목록이 있는 경우 텍스트 영역으로 상세 표시
        if report['errors']:
            ttk.Label(content_frame, text="에러 파일 목록:", font=("Malgun Gothic", 9, "bold")).pack(anchor=tk.W, pady=(10, 2))
            
            txt_frame = ttk.Frame(content_frame)
            txt_frame.pack(fill=tk.BOTH, expand=True, pady=5)
            
            err_text = tk.Text(txt_frame, height=8, font=("Consolas", 8))
            err_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            
            err_scroll = ttk.Scrollbar(txt_frame, orient=tk.VERTICAL, command=err_text.yview)
            err_scroll.pack(side=tk.RIGHT, fill=tk.Y)
            err_text.config(yscrollcommand=err_scroll.set)
            
            for path, err in report['errors']:
                err_text.insert(tk.END, f"파일: {path}\n사유: {err}\n{'-'*50}\n")
            err_text.config(state=tk.DISABLED)
            
        # 닫기 및 폴더 열기 버튼
        btn_frame = ttk.Frame(content_frame)
        btn_frame.pack(fill=tk.X, pady=(15, 0))
        
        ttk.Button(btn_frame, text="확인", command=report_win.destroy, width=12).pack(side=tk.RIGHT, padx=5)
        if self.last_dest_dir and os.path.exists(self.last_dest_dir):
            ttk.Button(btn_frame, text="출력 폴더 열기", command=lambda: [self.open_output_folder(), report_win.destroy()], width=15).pack(side=tk.RIGHT, padx=5)
