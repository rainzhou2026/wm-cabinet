"""离线铭牌识别，测试数据只经内存传递。"""
from io import BytesIO
from pathlib import Path
import sys
from unittest import TestCase, skipUnless
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont
from label_reader import read_label

PRODUCTS = Path(__file__).resolve().parents[1] / 'web' / 'products'


def picture(image, fmt='PNG', **kwargs):
    buffer = BytesIO()
    image.save(buffer, format=fmt, **kwargs)
    return buffer.getvalue()


class LabelReaderTest(TestCase):
    def test_invalid_photo(self):
        for data in [b'', b'not a photo']:
            with self.assertRaises(ValueError):
                read_label(data)
        with patch('label_reader.MAX_PIXELS', 100):
            with self.assertRaisesRegex(ValueError, '像素'):
                read_label(picture(Image.new('RGB', (40, 40))))

    @skipUnless(sys.platform == 'darwin', '需要 macOS Vision')
    def test_product_photos(self):
        for filename, model in [('vcma-escon.png', 'ESCON'), ('vcmp-ndr.png', 'NDR-120-24')]:
            with self.subTest(filename):
                result = read_label((PRODUCTS / filename).read_bytes())
                self.assertEqual(result['engine'], 'Apple Vision')
                self.assertTrue(model in result['text'].upper())

    @skipUnless(sys.platform == 'darwin', '需要 macOS Vision')
    def test_label_orientation_and_empty_image(self):
        label = Image.new('RGB', (600, 160), 'white')
        with self.assertRaisesRegex(ValueError, '未读到'):
            read_label(picture(label))
        font = ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf', 70)
        ImageDraw.Draw(label).text((30, 45), 'NDR-120-24', font=font, fill='black')
        exif = Image.Exif()
        exif[274] = 6
        for data in [picture(label.transpose(Image.Transpose.ROTATE_90), 'JPEG', exif=exif),
                     picture(label.transpose(Image.Transpose.ROTATE_180), 'WEBP')]:
            self.assertTrue('NDR-120-24' in read_label(data)['text'])

    def test_tesseract_selection(self):
        data = picture(Image.new('RGB', (100, 40)))
        with patch('label_reader.sys.platform', 'win32'), patch('label_reader.shutil.which') as which:
            which.return_value = None
            with self.assertRaisesRegex(ValueError, '未找到 Tesseract'):
                read_label(data)
            which.return_value = 'tesseract'
            with patch('label_reader._run', side_effect=['eng\nchi_sim', 'NDR-120-24']) as run:
                self.assertEqual(read_label(data), {'engine': 'Tesseract', 'text': 'NDR-120-24'})
                command, photo, _ = run.call_args.args
                self.assertIn('eng+chi_sim', command)
                self.assertEqual(command[1:3], ['stdin', 'stdout'])
                self.assertTrue(photo.startswith(b'\x89PNG'))
