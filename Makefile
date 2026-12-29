PREFIX ?= /usr/local
SYSCONF ?= /etc
DESTDIR ?=
ID = io.github.therealmatthew4.DroidDialer
LIB = $(PREFIX)/lib/droiddialer
SHARE = $(DESTDIR)$(PREFIX)/share

all:
	@echo "Nothing to build. Run: sudo make install"

install:
	install -d $(DESTDIR)$(LIB)/droiddialer/icons $(DESTDIR)$(PREFIX)/bin $(SHARE)/applications $(SHARE)/metainfo \
		$(SHARE)/icons/hicolor/scalable/apps $(DESTDIR)$(SYSCONF)/xdg/autostart
	install -m644 droiddialer/*.py $(DESTDIR)$(LIB)/droiddialer/
	install -m644 droiddialer/icons/*.svg $(DESTDIR)$(LIB)/droiddialer/icons/
	sed "s|@LIB@|$(LIB)|" data/droiddialer.in > $(DESTDIR)$(PREFIX)/bin/droiddialer
	chmod 755 $(DESTDIR)$(PREFIX)/bin/droiddialer
	sed "s|@BIN@|$(PREFIX)/bin|" data/$(ID).desktop.in > $(SHARE)/applications/$(ID).desktop
	sed "s|@BIN@|$(PREFIX)/bin|" data/$(ID).Service.desktop.in > $(DESTDIR)$(SYSCONF)/xdg/autostart/$(ID).Service.desktop
	install -m644 data/$(ID).metainfo.xml $(SHARE)/metainfo/
	install -m644 data/$(ID).svg $(SHARE)/icons/hicolor/scalable/apps/

uninstall:
	rm -rf $(DESTDIR)$(LIB)
	rm -f $(DESTDIR)$(PREFIX)/bin/droiddialer $(SHARE)/applications/$(ID).desktop $(SHARE)/metainfo/$(ID).metainfo.xml \
		$(SHARE)/icons/hicolor/scalable/apps/$(ID).svg $(DESTDIR)$(SYSCONF)/xdg/autostart/$(ID).Service.desktop

check:
	tests/run.sh

.PHONY: all install uninstall check
