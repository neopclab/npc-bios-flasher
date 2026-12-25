<div align="center">
  <img src="docs/previews/neopc.svg" width="72" height="72" alt="NeoPC">
  <h1>NeoPC GPU BIOS Flasher</h1>
  <p>Резервное копирование, проверка и прошивка VBIOS видеокарт <strong>NVIDIA</strong> и <strong>AMD</strong>.</p>
  <p>
    <kbd>Windows x64</kbd> &nbsp; <kbd>1.0.0rc1</kbd> &nbsp; <kbd>EN / RU</kbd>
  </p>
</div>

![NeoPC GPU BIOS Flasher — выбор карты, движка и образа прошивки](docs/previews/burgundy-flash.png)

<p align="center">
  <a href="docs/previews/burgundy-library.png">Библиотека</a> &nbsp;·&nbsp;
  <a href="docs/previews/burgundy-settings.png">Настройки</a> &nbsp;·&nbsp;
  <a href="docs/engines.md">Движки</a> &nbsp;·&nbsp;
  <a href="docs/validation.md">Результаты тестов</a>
</p>

## Возможности

| Раздел | Что делает программа |
| --- | --- |
| **Видеокарта** | Определяет карту по PCI и выбирает NVFlash 5.867 x64 или AMDVBFlash 3.31. |
| **Библиотека** | Поиск ROM и BIN по имени, версии, PCI ID и SHA-256. Фильтр по выбранной карте. |
| **Проверка** | Сравнение образа с резервной копией. При ошибке приложение показывает причину блокировки. |
| **Прошивка** | Перед записью сохраняется текущий VBIOS. После записи программа повторно читает память и побайтово сверяет результат. |

> [!WARNING]
> Версия 1.0.0rc1 прошла тесты с виртуальной EEPROM. Запись на физическую карту ещё не проверена на стенде. Совпадение PCI ID не гарантирует совместимость платы и памяти.

## Запуск

Установите Python 3.12 x64 и выполните команды в PowerShell из корня проекта. Для просмотра библиотеки и проверки файлов движки не нужны.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe main.py
```

- **Settings → Русский** меняет язык до закрытия приложения.
- **Ctrl+O** открывает образ для проверки. **Ctrl+F** активирует поиск в библиотеке или копиях.
- **Original Backup** означает совпадение SHA-256 с проверенной копией этой карты. Заводское происхождение образа не подтверждается.

## Сборка EXE

Для аппаратных операций и сборки поместите [пять файлов движков](docs/engines.md#комплект-для-сборки) в `.local-engines/`. Получить их нужно отдельно. Если AMDVBFlash сообщит об отсутствии драйвера, приложение запросит его установку через UAC.

```powershell
.\build.ps1
```

Скрипт запускает тесты, сверяет SHA-256 движков и проверяет готовый `dist/NeoPC-GPU-BIOS-Flasher.exe`. При переносе на другой ПК сохраните рядом папку `bin` с библиотекой, копиями и журналами.
