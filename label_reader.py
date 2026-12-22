"""离线读取铭牌。图片经标准输入交给本机识别引擎，不写入工程或临时文件。"""
from io import BytesIO
import json
import shutil
import subprocess
import sys

MAX_BYTES = 32 * 1024 * 1024
MAX_PIXELS = 25_000_000
_BAD_IMAGE = '无法读取铭牌照片，请选用清晰的 JPEG、PNG 或 WebP 图片'
_TOO_LARGE = '铭牌照片超过 2500 万像素，请裁剪到铭牌区域后重试'

# JXA 直接调用系统 ImageIO 和 Vision，无需 Xcode、第三方服务或 Python 桥接库。
_VISION = r"""
ObjC.import('ImageIO')
ObjC.import('Vision')

function recognize(data, orientation) {
    const handler = $.VNImageRequestHandler.alloc.initWithDataOrientationOptions(
        data, orientation, $.NSDictionary.dictionary)
    const request = $.VNRecognizeTextRequest.alloc.init
    request.recognitionLanguages = ['en-US', 'zh-Hans']
    request.usesLanguageCorrection = false
    if (!handler.performRequestsError($.NSArray.arrayWithObject(request), null))
        throw Error('Vision')
    const lines = []
    let score = 0
    for (const observation of ObjC.unwrap(request.results)) {
        const candidate = observation.topCandidates(1).firstObject
        const line = ObjC.unwrap(candidate.string)
        lines.push(line)
        score += line.replace(/\s/g, '').length * candidate.confidence
    }
    return {text: lines.join('\n'), score: score}
}

function run(argv) {
    const data = $.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile
    const source = $.CGImageSourceCreateWithData(data, null)
    if (Number($.CGImageSourceGetCount(source)) !== 1 || $.CGImageSourceGetStatus(source) !== 0)
        return '{"error":"image"}'
    const type = ObjC.unwrap(ObjC.castRefToObject($.CGImageSourceGetType(source)))
    if (!['public.jpeg','public.png','org.webmproject.webp','public.heic','public.heif'].includes(type))
        return '{"error":"image"}'
    const props = ObjC.castRefToObject($.CGImageSourceCopyPropertiesAtIndex(source, 0, null))
    const field = name => ObjC.unwrap(props.objectForKey(name))
    const pixels = field('PixelWidth') * field('PixelHeight')
    if (!(pixels > 0)) return '{"error":"image"}'
    if (pixels > Number(argv[0])) return '{"error":"size"}'

    // EXIF 校正后，再比较正反方向，处理拍摄时铭牌本身倒置的情况。
    const orientation = field('Orientation') || 1
    const upright = recognize(data, orientation)
    const flipped = recognize(data, [0,3,4,1,2,7,8,5,6][orientation] || 3)
    return JSON.stringify(flipped.score > upright.score ? flipped : upright)
}
"""


def _run(command, data, engine):
    try:
        result = subprocess.run(command, input=data, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=45, check=True)
        return result.stdout.decode('utf-8').strip()
    except subprocess.TimeoutExpired as exc:
        raise ValueError('本机识别超时，请裁剪到铭牌区域后重试') from exc
    except (OSError, subprocess.CalledProcessError, UnicodeError) as exc:
        raise ValueError(f'{engine} 未能识别这张照片，请改用清晰的 JPEG 或 PNG 铭牌近照') from exc


def _vision(data):
    engine = 'Apple Vision'
    raw = _run(['/usr/bin/osascript', '-l', 'JavaScript', '-e', _VISION, str(MAX_PIXELS)], data, engine)
    try:
        result = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError('无法读取 Apple Vision 识别结果') from exc
    if result.get('error'):
        raise ValueError(_TOO_LARGE if result['error'] == 'size' else _BAD_IMAGE)
    return result['text'], engine


def _tesseract(data):
    from PIL import Image, ImageOps

    try:
        with Image.open(BytesIO(data), formats=['JPEG', 'PNG', 'WEBP']) as image:
            if image.width * image.height > MAX_PIXELS:
                raise ValueError(_TOO_LARGE)
            if getattr(image, 'is_animated', False):
                raise ValueError(_BAD_IMAGE)
            image.draft('RGB', (2400, 2400))
            photo = ImageOps.exif_transpose(image)
            if photo.mode == 'CMYK':
                photo = photo.convert('RGB')
            photo.info.clear()
    except Image.DecompressionBombError as exc:
        raise ValueError(_TOO_LARGE) from exc
    except (OSError, SyntaxError, KeyError) as exc:
        raise ValueError(_BAD_IMAGE) from exc

    executable = shutil.which('tesseract')
    if not executable:
        raise ValueError('本机未找到 Tesseract，请安装并加入 PATH，或手动录入型号')
    engine = 'Tesseract'
    languages = _run([executable, '--list-langs'], b'', engine).splitlines()
    language = '+'.join(name for name in ('eng', 'chi_sim') if name in languages)
    if not language:
        raise ValueError('本机 Tesseract 缺少英文或简体中文语言包，请手动录入型号')
    photo.thumbnail((3200, 3200))
    buffer = BytesIO()
    photo.save(buffer, format='PNG')
    text = _run([executable, 'stdin', 'stdout', '-l', language, '--psm', '11'], buffer.getvalue(), engine)
    return text, engine


def read_label(data: bytes) -> dict:
    """返回本机识别的文字和引擎名称，供型号匹配使用。"""
    if not isinstance(data, bytes) or not data or len(data) > MAX_BYTES:
        raise ValueError('铭牌照片为空或超过 32 MB')
    text, engine = _vision(data) if sys.platform == 'darwin' else _tesseract(data)
    if not text.strip():
        raise ValueError('未读到铭牌文字，请正对铭牌拍摄，避开反光并对焦型号')
    return {'text': text.strip(), 'engine': engine}
