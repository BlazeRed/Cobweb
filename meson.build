project('cobweb', version: '0.1.0', meson_version: '>= 1.0')

app_id = 'io.github.BlazeRed.Cobweb'
pkgdatadir = get_option('prefix') / get_option('datadir') / 'cobweb'

python = import('python').find_installation('python3')

configure_file(
  input: 'cobweb.in',
  output: 'cobweb',
  configuration: {
    'PYTHON': python.full_path(),
    'PKGDATADIR': pkgdatadir,
    'VERSION': meson.project_version(),
  },
  install: true,
  install_dir: get_option('bindir'),
  install_mode: 'rwxr-xr-x',
)

install_subdir('cobweb', install_dir: pkgdatadir, exclude_directories: ['__pycache__', 'core/__pycache__', 'ui/__pycache__'])

subdir('data')
import('gnome').post_install(glib_compile_schemas: true)

test('unit', python, args: ['-m', 'unittest', '-v'], workdir: meson.project_source_root())
