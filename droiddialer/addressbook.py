"""Contacts from the desktop's address book (evolution-data-server, used by GNOME Contacts and Phosh). Optional."""
import threading
from .store import vcards

def read(done):
    """Read them on a thread, as the first start can be slow, and hand the list to done(). Nothing is written."""
    def work():
        found = []
        try:
            import gi
            gi.require_version("EBook", "1.2")
            gi.require_version("EDataServer", "1.2")
            from gi.repository import EBook, EDataServer
            registry = EDataServer.SourceRegistry.new_sync(None)
            for source in registry.list_enabled(EDataServer.SOURCE_EXTENSION_ADDRESS_BOOK):
                try:
                    client = EBook.BookClient.connect_sync(source, 10, None)
                    _ok, people = client.get_contacts_sync('(contains "full_name" "")', None)
                except Exception as e:                  # one address book that is offline must not hide the others
                    print("address book:", e, flush=True)
                    continue
                for p in people:
                    try:
                        card = p.to_string()
                    except TypeError:                   # older versions want to be told the format
                        card = p.to_string(1)
                    for i, (name, number) in enumerate(vcards(card)):
                        found.append({"id": "%s/%s/%d" % (source.get_uid(), p.get_property("id"), i), "name": name,
                                      "number": number, "desktop": True})
        except Exception as e:                          # not installed, or not running
            print("no desktop address book:", e, flush=True)
        done(found)
    threading.Thread(target=work, daemon=True).start()
