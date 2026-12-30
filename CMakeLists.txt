# == DO NOT EDIT THE FOLLOWING LINES for the Raspberry Pi Pico VS Code Extension to work ==
if(WIN32)
    set(USERHOME $ENV{USERPROFILE})
else()
    set(USERHOME $ENV{HOME})
endif()
set(sdkVersion 2.1.1)
set(toolchainVersion 14_2_Rel1)
set(picotoolVersion 2.1.1)
set(picoVscode ${USERHOME}/.pico-sdk/cmake/pico-vscode.cmake)
if (EXISTS ${picoVscode})
    include(${picoVscode})
endif()
# ====================================================================================
cmake_minimum_required(VERSION 3.13)

option(ADD_HPGL "Add HPGL plugin" OFF)

# The board and all options come from one file, machines/<name>.ini. build.ps1 -Machine <name> picks it;
# so does -DMACHINE=<name>. machine.py checks it and writes machine.h, which every source file gets, and
# machine.cmake, which sets PICO_BOARD and the ADD_ options used below.
set(MACHINE cncbuild CACHE STRING "Machine file in the machines folder")
set(MACHINE_DIR ${CMAKE_BINARY_DIR}/machine)
find_package(Python3 REQUIRED COMPONENTS Interpreter)
execute_process(COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_LIST_DIR}/scripts/machine.py
                generate ${MACHINE} --out ${MACHINE_DIR}
                RESULT_VARIABLE machine_result ERROR_VARIABLE machine_error OUTPUT_VARIABLE machine_output)
if(NOT machine_result EQUAL 0)
    message(FATAL_ERROR "${machine_output}${machine_error}")
endif()
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
             ${CMAKE_CURRENT_LIST_DIR}/machines/${MACHINE}.ini
             ${CMAKE_CURRENT_LIST_DIR}/scripts/machine.py
             ${CMAKE_CURRENT_LIST_DIR}/driver.json)
include(${MACHINE_DIR}/machine.cmake)

include(pico_sdk_import.cmake)

if(ADD_WIFI OR ADD_ETHERNET)
    include(networking/CMakeLists.txt)
    include(webui/CMakeLists.txt)
    if(ADD_mDNS OR ADD_MQTT)
        set(LWIP_DIR ${PICO_SDK_PATH}/lib/lwip)
        include(${LWIP_DIR}/src/Filelists.cmake)
    endif()
endif()

include(grbl/CMakeLists.txt)
include(fatfs/CMakeLists.txt)
include(motors/CMakeLists.txt)
include(trinamic/CMakeLists.txt)
include(spindle/CMakeLists.txt)
include(sdcard/CMakeLists.txt)
include(keypad/CMakeLists.txt)
include(eeprom/CMakeLists.txt)
include(fans/CMakeLists.txt)
include(bluetooth/CMakeLists.txt)
include(embroidery/CMakeLists.txt)
include(plasma/CMakeLists.txt)
include(laser/CMakeLists.txt)
include(plugins/CMakeLists.txt)
if(ADD_HPGL)
    include(hpgl/CMakeLists.txt)
endif()

project(grblHAL)
pico_sdk_init()

if(AddMyPlugin)
    add_executable(grblHAL
    main.c
    driver.c
    serial.c
    usb_serial.c
    stdio_usb_descriptors.c
    driver_spindles.c
    flash.c
    i2c.c
    spi.c
    thcad2.c
    sr16_out.c
    ioports.c
    ioports_analog.c
    timers.c
    tmc_uart.c
    my_plugin.c
    boards/pico_cnc.c
    boards/flexihal2350.c
    boards/btt_skr_pico_10.c
    boards/slblite.c
    littlefs/lfs.c
    littlefs/lfs_util.c
    littlefs_hal.c
    )
else()
    add_executable(grblHAL
    main.c
    driver.c
    serial.c
    usb_serial.c
    stdio_usb_descriptors.c
    driver_spindles.c
    flash.c
    i2c.c
    spi.c
    thcad2.c
    sr16_out.c
    ioports.c
    ioports_analog.c
    timers.c
    tmc_uart.c
    boards/pico_cnc.c
    boards/flexihal2350.c
    boards/btt_skr_pico_10.c
    boards/slblite.c
    littlefs/lfs.c
    littlefs/lfs_util.c
    littlefs_hal.c
    )
endif()

pico_generate_pio_header(grblHAL ${CMAKE_CURRENT_LIST_DIR}/driverPIO.pio)

# build_stamp.h: provenance + git-tag-derived FIRMWARE_VERSION for the srw/combined core
# (grbl.h and report.c pick it up via __has_include). Generated into the build tree at
# build time, before any grblHAL TU compiles; the script leaves the file untouched when
# the git state is unchanged so a no-op ninja run stays a no-op (see scripts/gen_build_stamp.cmake).
add_custom_target(build_stamp ALL
 COMMAND ${CMAKE_COMMAND}
  -DOUT_FILE=${CMAKE_BINARY_DIR}/build_stamp/build_stamp.h
  -DDRV_DIR=${CMAKE_CURRENT_LIST_DIR}
  -DGRBL_DIR=${CMAKE_CURRENT_LIST_DIR}/grbl
  -DMACHINE=${MACHINE}
  -P ${CMAKE_CURRENT_LIST_DIR}/scripts/gen_build_stamp.cmake
 BYPRODUCTS ${CMAKE_BINARY_DIR}/build_stamp/build_stamp.h
 COMMENT "Refreshing build_stamp.h"
)
add_dependencies(grblHAL build_stamp)
target_include_directories(grblHAL PRIVATE ${CMAKE_BINARY_DIR}/build_stamp)

if(PICO_BOARD STREQUAL "pico" OR PICO_BOARD STREQUAL "pico_w")
target_compile_definitions(grblHAL PUBLIC RP_MCU=2040)
if(PICO_SDK_VERSION_STRING VERSION_GREATER_EQUAL "2.1.1")
target_compile_definitions(grblHAL PUBLIC PICO_USE_FASTEST_SUPPORTED_CLOCK=1)
endif()
else()
target_compile_definitions(grblHAL PUBLIC RP_MCU=2350)
endif()
target_compile_definitions(grblHAL PUBLIC RP2040)
target_compile_definitions(grblHAL PUBLIC NEW_FATFS)

# After the build's own -D symbols and ahead of everything else, in every source file.
target_compile_options(grblHAL PRIVATE "$<$<COMPILE_LANGUAGE:C,CXX>:SHELL:-include \"${MACHINE_DIR}/machine.h\">")

# Plugin-compat shims: upstream Plugin_networking (mDNS TXT records in wiznet/enet.c)
# still prints GRBL_BUILD and GRBL_VERSION, which the srw/combined core deleted. The
# records are informational only, nothing parses them: build=0 reads as "unversioned",
# version=1.1f is the frozen grbl-dialect string upstream's grbl.h carried.
target_compile_definitions(grblHAL PUBLIC GRBL_BUILD=0)
target_compile_definitions(grblHAL PUBLIC "GRBL_VERSION=\"1.1f\"")
# lwIP 2.2 (SDK 2.1.1) dropped the TTL argument from the mDNS calls; Plugin_networking still passes it
# unless MDNS_TTL is defined.
target_compile_definitions(grblHAL PUBLIC "MDNS_TTL=")

if(ADD_WIFI)
    target_compile_definitions(grblHAL PUBLIC WIFI_ENABLE=1)
    target_compile_definitions(grblHAL PUBLIC NDEBUG)
    target_compile_definitions(grblHAL PUBLIC LWIP_CHKSUM_ALGORITHM=3)
    target_sources(grblHAL PRIVATE
     wifi.c
    )
    target_link_libraries(grblHAL PRIVATE
     pico_cyw43_arch_lwip_poll
    )
endif()

if(ADD_ETHERNET)
    target_compile_definitions(grblHAL PUBLIC ETHERNET_ENABLE=1)
    target_compile_definitions(grblHAL PUBLIC CYW43_LWIP=0)
    target_compile_definitions(grblHAL PUBLIC LWIP_NOASSERT)
    include(networking/wiznet/CMakeLists.txt)
    target_sources(grblHAL PRIVATE
     w5x00_ll_driver.c
    )
    target_link_libraries(grblHAL PRIVATE
     wiznet
     pico_lwip
     pico_lwip_nosys
    )
endif()

if(ADD_WIFI OR ADD_ETHERNET)
    target_compile_definitions(grblHAL PUBLIC WEBUI_AUTO_REPORT_INTERVAL=0)
    if(ADD_mDNS)
        target_compile_definitions(grblHAL PUBLIC LWIP_IGMP=1)
        target_compile_definitions(grblHAL PUBLIC LWIP_NUM_NETIF_CLIENT_DATA=1)
        target_compile_definitions(grblHAL PUBLIC LWIP_MDNS_RESPONDER=1)
        target_compile_definitions(grblHAL PUBLIC MDNS_MAX_SERVICES=8)
        target_compile_definitions(grblHAL PUBLIC MDNS_ENABLE=1)
        target_sources(grblHAL PRIVATE
         ${lwipmdns_SRCS}
        )
    endif()
    if(ADD_MQTT)
        target_compile_definitions(grblHAL PUBLIC MQTT_ENABLE=1)
        target_sources(grblHAL PRIVATE
         ${lwipmqtt_SRCS}
        )
        target_link_libraries(grblHAL PRIVATE
            pico_lwip_mqtt
        )
    endif()
    target_link_libraries(grblHAL PRIVATE
     networking
     webui
    )
endif()

if(ADD_BLUETOOTH)
    target_compile_definitions(grblHAL PUBLIC BLUETOOTH_ENABLE=1)
    target_compile_definitions(grblHAL PUBLIC NDEBUG)
    target_sources(grblHAL PRIVATE
     bt_native.c
    )
    target_include_directories(grblHAL PRIVATE ${PICO_SDK_PATH}/lib/btstack/src)
    target_link_libraries(grblHAL PRIVATE
     pico_btstack_classic
     pico_btstack_ble
     pico_btstack_cyw43
    )
    if(NOT ADD_WIFI)
        target_compile_definitions(grblHAL PUBLIC CYW43_LWIP=0)
        target_link_libraries(grblHAL PRIVATE
         pico_cyw43_arch_poll
        )
    endif()
endif()

if(AddMyPlugin)
    target_sources(grblHAL PRIVATE
     my_plugin.c
    )
endif()

if(ADD_HPGL)
    target_sources(grblHAL PRIVATE
     boards/citoh_cx6000.c
    )
    target_link_libraries(grblHAL PRIVATE
     hpgl
    )
endif()

target_include_directories(grblHAL PRIVATE ${CMAKE_CURRENT_LIST_DIR})
if(PICO_PLATFORM STREQUAL "rp2040" OR PICO_BOARD STREQUAL "pico" OR PICO_BOARD STREQUAL "pico_w")
target_compile_definitions(grblHAL PUBLIC RP_MCU=2040)
target_link_libraries(grblHAL PRIVATE
 hardware_rtc
)
else()
target_compile_definitions(grblHAL PUBLIC RP_MCU=2350)
endif()

target_link_libraries(grblHAL PRIVATE
 grbl
 fatfs
 sdcard
 motors
 trinamic
 spindle
 keypad
 fans
 laser
 bluetooth
 eeprom
 plasma
 misc_plugins
 embroidery
 tinyusb_device_unmarked
 pico_stdlib
 pico_unique_id
 pico_aon_timer
 cmsis_core
 hardware_adc
 hardware_dma
 hardware_uart
 hardware_pio
 hardware_i2c
 hardware_spi
 hardware_gpio
 hardware_pwm
 hardware_clocks
 hardware_flash
 hardware_watchdog
)

pico_add_extra_outputs(grblHAL)

unset(PICO_BOARD CACHE)
unset(ADD_HPGL CACHE)
#target_compile_options(grblHAL PRIVATE -Og)
#add_compile_options("$<$<CONFIG:Debug>:-Og>")
