import sys
from importlib.metadata import distribution
from pathlib import Path

from cx_Freeze import ConstantsModule, Executable, Freezer, Module, build_exe, setup

import version


class ReleaseConstants(ConstantsModule):
    def create(self, tmp_path: Path, modules: list[Module]) -> Path:
        # cx_Freeze's default create() adds the hostname after processing user constants.
        path = tmp_path / f"{self.module_name}.py"
        path.write_text("".join(f"{key} = {value!r}\n" for key, value in self.values.items()), encoding="utf-8")
        return path


class ReleaseBuild(build_exe):
    def run(self):
        self.run_command("egg_info")
        metadata = self.distribution.metadata
        constants = ReleaseConstants(metadata.version, self.distribution.executables[0].copyright,
                                     constants=self.constants)
        options = {key: getattr(self, key) for key in self.list_options if key not in ("constants", "include_path")}
        freezer = Freezer(
            self.distribution.executables, constants, target_dir=self.build_exe, metadata=metadata,
            path=self.path, optimize=self.optimize, compress=not self.no_compress, silent=self.silent,
            include_msvcr=self.include_msvcr, include_msvcr_version=self.include_msvcr_version,
            include_frozen_modules=self.include_frozen_modules, zip_filename=self.zip_filename, **options,
        )
        freezer.freeze()
        freezer.print_report()


def runtime_licenses():
    yield Path(sys.base_prefix) / "LICENSE.txt", "licenses/Python.txt"
    for package in ("colorama", "loguru", "packaging", "rusty-desktop-icons", "win32-setctime"):
        dist = distribution(package)
        files = [p for p in dist.files or () if ".dist-info/licenses/" in str(p)]
        if not files:
            raise RuntimeError(f"Missing license files for {package}")
        for file in files:
            yield dist.locate_file(file), f"licenses/{package}/{file.name}"


build_options = {
    'build_exe': 'build/exe',
    'replace_paths': [('*', '')],
    'packages': ['rusty_desktop_icons'],
    'includes': ['PySide6.QtOpenGL'],
    'excludes': [
        'src.positioner_ui',
        'PySide6.examples', 'PySide6.include', 'PySide6.glue', 'PySide6.resources',
        'PySide6.scripts', 'PySide6.support', 'PySide6.translations', 'PySide6.typesystems',
        'PySide6.qml.QtQuick3D', 'PySide6.qml.Qt3D'#, 'PySide6.', 'PySide6.',
    ],
    'bin_excludes': [
        'Qt6WebEngineCore.dll', 'Qt6WebEngineWidgets.dll', 'lupdate.exe', 'Qt6Charts.dll', 'assistant.exe',
        'Qt3DRender.pyd', 'Qt6DataVisualization.dll', 'Qt6LanguageServer.dll', 'linguist.exe',
        'Qt6Quick3D.dll', 'Qt6Bluetooth.dll', 'designer.exe', 'opengl32sw.dll',
        'Qt6Designer.dll', 'Qt6Pdf.dll', 'd3dcompiler_47.dll', 'Qt63DRender.dll', 'Qt6DesignerComponents.dll',
        'Qt6Quick3DRuntimeRender.dll', 'Qt6ShaderTools.dll',
    ],
    'include_files': [
        ('version.json', 'version.json'),
        ('src/positioner_ui', 'lib/src/positioner_ui'),
        ('LICENSE', 'LICENSE'),
        ('licenses', 'licenses'),
        *runtime_licenses(),
    ],
    'constants': [f'VERSION="{version.version}"']
}


base = 'Win32GUI' if sys.platform=='win32' else None # 'console'

executables = [
    Executable(
        str(Path('main.py').resolve()),
        base=base,
        target_name=version.exe_target_name,
        icon='src/positioner_ui/assets/favicon_positioner.ico'
    )
]

setup(
    cmdclass={'build_exe': ReleaseBuild},
    name=version.exe_target_name,
    version=version.version,
    description='Manage Desktop icons position[Windows only]',
    options={'build_exe': build_options},
    executables=executables
)
