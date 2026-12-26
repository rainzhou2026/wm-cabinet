"""使用已安装的 setuptools 和 wheel 构建本地安装包。"""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
from setuptools import setup

root=Path(__file__).resolve().parent
os.chdir(root)
scratch=Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex')/'task-tmp'
scratch.mkdir(exist_ok=True,parents=True)
with TemporaryDirectory(prefix='cabinet-build-',dir=scratch) as work:
    os.environ['TMPDIR']=work
    setup(name='wm-cabinet',version='0.5.0',description='WM Cabinet electrical design, component import, wiring training and EPLAN integration',
          python_requires='>=3.10',install_requires=(root/'requirements.txt').read_text().splitlines(),
          packages=['wm_cabinet','wm_cabinet.eplan'],package_dir={'wm_cabinet':'.'},
          package_data={'wm_cabinet':['profiles/*.json','profiles/trusted-hosts.txt','recipes/*.json','standards/*.json','web/*.*','web/vendor/*','web/products/*','eplan/*.ps1','eplan/*.cs','eplan/*.csproj','eplan/m0.json']},
          exclude_package_data={'wm_cabinet':['.DS_Store']},
          entry_points={'console_scripts':['wm-cabinet=wm_cabinet.server:serve']},
          script_args=['-q','egg_info','--egg-base',work,'build','--build-base',work+'/build',
                       'bdist_wheel','--bdist-dir',work+'/wheel','--dist-dir',str(root/'dist')])
