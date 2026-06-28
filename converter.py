import os
import time
from PIL import Image, UnidentifiedImageError

def get_unique_filename(directory, base_name, extension, overwrite=False):
    """
    중복되지 않는 파일명을 반환합니다.
    overwrite가 False이면 파일명 뒤에 _1, _2 등을 붙입니다.
    """
    ext = extension.lower()
    if not ext.startswith('.'):
        ext = '.' + ext
        
    out_name = f"{base_name}{ext}"
    out_path = os.path.join(directory, out_name)
    
    if overwrite or not os.path.exists(out_path):
        return out_path
        
    counter = 1
    while True:
        out_name = f"{base_name}_{counter}{ext}"
        out_path = os.path.join(directory, out_name)
        if not os.path.exists(out_path):
            return out_path
        counter += 1

def convert_single_image(file_path, output_format, quality, lossless, save_to_source_dir, output_dir, overwrite, prefix, suffix, resize_width, resize_height, keep_aspect_ratio):
    """
    단일 이미지를 변환하여 저장하고, (원본 크기, 변환된 크기) 튜플을 반환합니다.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"파일을 찾을 수 없습니다: {file_path}")
        
    original_size = os.path.getsize(file_path)
    
    # 1. 이미지 로드
    try:
        # with 문을 사용하여 이미지를 완전히 닫아주도록 처리
        with Image.open(file_path) as img:
            # Pillow가 게으른 로딩을 하므로, 실제로 픽셀 데이터를 메모리에 올리기 위해 load() 수행
            img.load()
    except (UnidentifiedImageError, OSError) as e:
        raise ValueError(f"손상되었거나 지원하지 않는 이미지 포맷입니다. (에러: {str(e)})")
        
    # 2. 리사이즈 처리
    # LANCZOS 필터 사용 (Pillow 10+ 호환)
    resample_filter = getattr(Image, 'Resampling', Image).LANCZOS
    orig_w, orig_h = img.size
    new_w, new_h = orig_w, orig_h
    
    # 리사이즈 값 파싱 검증
    target_w = int(resize_width) if (resize_width is not None and str(resize_width).strip() != "") else None
    target_h = int(resize_height) if (resize_height is not None and str(resize_height).strip() != "") else None
    
    if target_w or target_h:
        if keep_aspect_ratio:
            if target_w and target_h:
                # 둘 다 지정된 경우 바운딩 박스 내에 맞춤
                ratio = min(target_w / orig_w, target_h / orig_h)
                new_w = max(1, int(orig_w * ratio))
                new_h = max(1, int(orig_h * ratio))
            elif target_w:
                # 가로만 지정
                ratio = target_w / orig_w
                new_w = target_w
                new_h = max(1, int(orig_h * ratio))
            elif target_h:
                # 세로만 지정
                ratio = target_h / orig_h
                new_w = max(1, int(orig_w * ratio))
                new_h = target_h
        else:
            # 비율 비유지
            new_w = target_w if target_w else orig_w
            new_h = target_h if target_h else orig_h
            
        if (new_w, new_h) != (orig_w, orig_h):
            img = img.resize((new_w, new_h), resample_filter)
            
    # 3. 투명 배경 합성 (JPG 변환 시 투명/알파 채널이 있으면 흰색 배경으로 합성)
    fmt = output_format.upper()
    if fmt == 'JPG' or fmt == 'JPEG':
        save_format = 'JPEG'
        ext = '.jpg'
        if img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info):
            # RGBA인 경우 배경 생성 후 알파 마스크 적용하여 붙이기
            rgba_img = img.convert('RGBA')
            background = Image.new('RGB', rgba_img.size, (255, 255, 255))
            background.paste(rgba_img, mask=rgba_img.split()[-1])
            img = background
        else:
            img = img.convert('RGB')
    elif fmt == 'PNG':
        save_format = 'PNG'
        ext = '.png'
    elif fmt == 'WEBP':
        save_format = 'WEBP'
        ext = '.webp'
    else:
        raise ValueError(f"지원하지 않는 출력 포맷입니다: {output_format}")
        
    # 4. 저장 폴더 설정
    if save_to_source_dir:
        dest_dir = os.path.dirname(file_path)
    else:
        if not output_dir:
            raise ValueError("출력 폴더가 지정되지 않았습니다.")
        dest_dir = output_dir
        
    if not os.path.exists(dest_dir):
        try:
            os.makedirs(dest_dir, exist_ok=True)
        except PermissionError:
            raise PermissionError(f"출력 폴더를 생성할 권한이 없습니다: {dest_dir}")
            
    # 5. 파일명 적용 (접두사/접미사)
    base_file_name = os.path.splitext(os.path.basename(file_path))[0]
    new_base_name = f"{prefix or ''}{base_file_name}{suffix or ''}"
    
    # 6. 최종 저장 경로 결정 (중복 방지 반영)
    try:
        final_dest_path = get_unique_filename(dest_dir, new_base_name, ext, overwrite=overwrite)
    except Exception as e:
        raise OSError(f"저장 경로 확인 중 오류가 발생했습니다: {str(e)}")
        
    # 7. 저장 옵션 구성 및 저장
    save_args = {}
    if save_format == 'JPEG':
        save_args['quality'] = quality
    elif save_format == 'WEBP':
        if lossless:
            save_args['lossless'] = True
        else:
            save_args['quality'] = quality
            
    try:
        img.save(final_dest_path, format=save_format, **save_args)
    except PermissionError:
        raise PermissionError(f"파일을 쓸 권한이 없습니다: {final_dest_path}")
    except Exception as e:
        raise OSError(f"파일 저장 중 오류가 발생했습니다: {str(e)}")
        
    converted_size = os.path.getsize(final_dest_path)
    return original_size, converted_size, final_dest_path

def convert_images(file_paths, output_format, quality, lossless, save_to_source_dir, output_dir, overwrite, prefix, suffix, resize_width, resize_height, keep_aspect_ratio, progress_callback=None, cancel_event=None):
    """
    배치 이미지 변환을 수행하고 최종 리포트를 반환합니다.
    """
    success_count = 0
    failure_count = 0
    original_total_size = 0
    converted_total_size = 0
    errors = []
    converted_files = []
    
    total_files = len(file_paths)
    
    for idx, path in enumerate(file_paths):
        # 취소 이벤트 감지
        if cancel_event and cancel_event.is_set():
            break
            
        # UI 업데이트용 콜백
        if progress_callback:
            progress_callback(idx, total_files, path)
            
        try:
            orig_sz, conv_sz, dest_path = convert_single_image(
                file_path=path,
                output_format=output_format,
                quality=quality,
                lossless=lossless,
                save_to_source_dir=save_to_source_dir,
                output_dir=output_dir,
                overwrite=overwrite,
                prefix=prefix,
                suffix=suffix,
                resize_width=resize_width,
                resize_height=resize_height,
                keep_aspect_ratio=keep_aspect_ratio
            )
            success_count += 1
            original_total_size += orig_sz
            converted_total_size += conv_sz
            converted_files.append(dest_path)
        except Exception as e:
            failure_count += 1
            # 원본 파일 크기는 에러가 나도 통계상 존재하면 누적할 수 있으나, 실패했으므로 누적하지 않거나 예외 파일 크기를 읽어 반영
            try:
                if os.path.exists(path):
                    original_total_size += os.path.getsize(path)
            except:
                pass
            errors.append((path, str(e)))
            
    # 최종 진행 완료 콜백
    if progress_callback:
        progress_callback(success_count + failure_count, total_files, "작업 완료")
        
    # 용량 변화율 계산
    size_change_rate = 0.0
    if original_total_size > 0:
        size_change_rate = ((converted_total_size - original_total_size) / original_total_size) * 100
        
    is_cancelled = cancel_event.is_set() if cancel_event else False
    
    # 마지막으로 쓴 디렉토리 경로 얻기 (출력 폴더 열기용)
    last_dest_dir = None
    if converted_files:
        last_dest_dir = os.path.dirname(converted_files[-1])
    elif not save_to_source_dir and output_dir:
        last_dest_dir = output_dir
    elif file_paths:
        last_dest_dir = os.path.dirname(file_paths[0])
        
    return {
        'success_count': success_count,
        'failure_count': failure_count,
        'original_total_size': original_total_size,
        'converted_total_size': converted_total_size,
        'size_change_rate': size_change_rate,
        'errors': errors,
        'cancelled': is_cancelled,
        'last_dest_dir': last_dest_dir
    }
