# Bambu Preset Tool

![Build](https://img.shields.io/badge/build-passing-brightgreen)
[![License](https://img.shields.io/badge/license-MIT-blue)](https://opensource.org/licenses/MIT)

**Bambu Preset Tool** is a handy tool for calculating values like retraction distance based on calibration results. It then puts those calculated values into the config files for processes and filaments for bambu studio. Only works for bambu printers within bambu studio. This project is a one off thing and is abandoned.

## Features
add description of what is done with preset files
- **Automaticly Detect Presets** from bambu studio file paths and create a selectable list of them.
- **Reading and Writing** to bambu studio process and filament presets. Features a selector for what files to read and write to along with a confirmation prompt before modifying any files.
- **Dynamic Speed Calculation** calculates speeds based on a "base speed", which is a speed calculated from max volumetric speed, line width and layer height. This base speed gets multiplied with different percentages to give optimal speed values that are then saved.
- **Optimal Nozzle Temp** can also be calculated based on data from a temp tower. The user submits the best temp from a temp tower, and the script then also sets the min and max temp in the preset based on it.
- **Retraction Distance** calculation based off of a retraction calibration model. Input the start length, step size and good rings. The script then calulates the retraction distance based on those values.
- **Testing** can be done by changing the (hard coded) variable WRITE_PROTECTION in main.py. This makes it so that no matter if you type y or n in the save prompt, nothing gets saved.

## Setup
To set up the script, simply:
1. Clone the repo
```bash
git clone https://github.com/rikemannen/bambu-preset-tool.git
```

2. Navigate to the directory created
```bash
cd bambu-preset-tool
```

3. Run the script
```bash
python main.py
```

## Flags
### Flags

The script supports the following command-line flags:

- `--write-protection` or `--wp`: Enables write protection. When this flag is set, no changes will be saved to the configuration files, even if confirmed.

- `--method`: Specifies the operation mode. Acceptable values are:
   - `1`: Automatically calculate and apply speed settings to a process profile.
   - `2`: Calibrate and update nozzle temperatures in a filament profile.
   - `3`: Calibrate and update retraction distance in a filament profile.

- `--process-file` or `--process` or `--pf`: Specifies the path to the process configuration file. If not provided, the script will prompt the user to select one. This only works if method is also provided.

- `--filament-file` or `--filament` or `--ff`: Specifies the path to the filament configuration file. If not provided, the script will prompt the user to select one. This only works if method is also provided.

- `--value` or `--v`: Accepts a comma-separated list of values. These values are used for operations like retraction calibration or nozzle temperature calibration. Note that these values have to be provided in a string if more than one, for example "0.5, 0.1, 4", or just 0.5, outside of string for single value. This only works if method is also provided.

- `--prompt` or `--p`: Forces interactive confirmation for changes. Without this flag, changes are auto-confirmed when the script is ran by flags. 

- `--terminate` or `--t`: Determines whether the script exits after completing an operation. Set to `false` to return to manual mode after an automatic operation. Defaults to `true` if method is also provided, otherwise `false`.

## Contributing

Contributions are welcome! Open issues, submit pull requests, or suggest ideas.

1. Fork the repo
2. Create a new branch
3. Submit a PR

## License

This project is licensed under the MIT License.
