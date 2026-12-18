#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>

namespace fs = std::filesystem;


bool setCapsLockLED(bool state) {
    bool founded = false;
    for (const auto& entry : fs::directory_iterator("/sys/class/leds")) {
        std::string name = entry.path().filename().string();
        if (name.find("::capslock") != std::string::npos) {
            std::ofstream brightnessFile(entry.path() / "brightness");
            if (brightnessFile.is_open()) {
                brightnessFile << (state ? "1" : "0");
                founded |= true;
            }
        }
    }
    return founded;
}

int main() {
    if (!setCapsLockLED(false)) {
        std::cerr << "Failed to set LED. Try running with sudo or check udev rules.\n";
        return 1;
    }
    return 0;
}
