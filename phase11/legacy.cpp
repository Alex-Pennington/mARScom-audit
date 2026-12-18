// SPDX-License-Identifier: GPL-3.0-or-later
#include <chrono>
#include <iostream>
#include <stdexcept>
#include "classmodem.cpp"
#include "classconvertbaudot.cpp"
#include "classxml.cpp"
#include "classmessage.cpp"
#include "classmessagequeue.cpp"
#include "classroster.h"
#include "generated.inc"

Settings globalConfigSettings{};
bool g_ExitApplication = false;
struct { int RelayColor = 0; } WorkingVars;
constexpr int DebugFunctions = 0, Debug_clsRoster = 0;
#include "roster.inc"

template<typename F> void run(const char *name, F task) {
    auto start = std::chrono::steady_clock::now();
    for (int i = 0; i < 1000; ++i)
        if (!task()) throw std::runtime_error(name);
    std::cout << name << "," << std::chrono::duration<double,std::milli>(
        std::chrono::steady_clock::now()-start).count() << std::endl;
}
int main() {
    qInstallMessageHandler([](QtMsgType, const QMessageLogContext&, const QString&){});
    QByteArray xml("<V3PROTOCOL><HEADER><PRIORITY>4</PRIORITY></HEADER></V3PROTOCOL>");
    run("CP", [&]{ ClassMessage msg(xml); return msg.getMessagePriority()==4; });
    ClassMessage msg(xml);
    ClassMessageQueue queue;
    run("QUEUE", [&]{ return queue.insertMessage(&msg) && queue.getNextMessage()==&msg; });
    run("ADAPTER", []{ ClassModem device; return device.parent()==nullptr; });
    run("FORMAT", []{
        ClassConvertBaudot tx, rx;
        auto bytes = tx.convertASCIItoBaudot("TEST");
        return rx.convertBaudottoASCII(bytes).contains("TEST");
    });
    clsRoster roster;
    roster[2].CallSign = "TEST";
    run("MAP", [&]{return roster.searchCS("TEST") && roster.searchResult==2 && !roster.searchCS("MISS");});
}
