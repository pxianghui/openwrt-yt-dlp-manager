include $(TOPDIR)/rules.mk

LUCI_TITLE:=LuCI support for yt-dlp Manager
LUCI_DEPENDS:=+luci-base +rpcd +python3-light +python3-sqlite3 +python3-urllib +python3-uuid +python3-requests +python3-urllib3
LUCI_PKGARCH:=all
PKG_NAME:=luci-app-yt-dlp-manager
PKG_VERSION:=0.2.0
# R17: remove LuCI media-file browser and file-deletion controls; keep task management only.
PKG_RELEASE:=17

include $(INCLUDE_DIR)/package.mk

define Package/$(PKG_NAME)
  SECTION:=luci
  CATEGORY:=LuCI
  SUBMENU:=Applications
  TITLE:=$(LUCI_TITLE)
  DEPENDS:=$(LUCI_DEPENDS)
  PKGARCH:=$(LUCI_PKGARCH)
endef

define Package/$(PKG_NAME)/conffiles
/etc/config/yt-dlp-manager
endef

define Package/$(PKG_NAME)/description
  A secure LuCI task manager for yt-dlp downloads.
  The distribution provides the Python runtime dependencies.
  yt-dlp must be installed separately; FFmpeg is optional; it enables merging adaptive audio/video streams, audio extraction and some HLS workflows.
endef

define Build/Compile
endef

define Package/$(PKG_NAME)/postinst
#!/bin/sh
if [ -z "$${IPKG_INSTROOT}" ]; then
	/etc/init.d/yt-dlp-manager enable
	/etc/init.d/yt-dlp-manager start
	/etc/init.d/rpcd restart
fi
exit 0
endef

define Package/$(PKG_NAME)/install
	$(INSTALL_DIR) $(1)/www/luci-static/resources/view/yt-dlp-manager
	$(INSTALL_DATA) ./htdocs/luci-static/resources/view/yt-dlp-manager/*.js $(1)/www/luci-static/resources/view/yt-dlp-manager/
	$(INSTALL_DIR) $(1)/etc/uci-defaults
	$(INSTALL_BIN) ./root/etc/uci-defaults/90-yt-dlp-manager $(1)/etc/uci-defaults/90-yt-dlp-manager
	$(INSTALL_DIR) $(1)/etc/config
	$(INSTALL_CONF) ./root/etc/config/yt-dlp-manager $(1)/etc/config/yt-dlp-manager
	$(INSTALL_DIR) $(1)/etc/init.d
	$(INSTALL_BIN) ./package/yt-dlp-manager/files/yt-dlp-manager.init $(1)/etc/init.d/yt-dlp-manager
	$(INSTALL_DIR) $(1)/usr/lib/yt-dlp-manager
	$(INSTALL_BIN) ./package/yt-dlp-manager/files/common.py $(1)/usr/lib/yt-dlp-manager/common.py
	$(INSTALL_BIN) ./package/yt-dlp-manager/files/manager.py $(1)/usr/lib/yt-dlp-manager/manager.py
	$(INSTALL_BIN) ./package/yt-dlp-manager/files/worker.py $(1)/usr/lib/yt-dlp-manager/worker.py
	$(INSTALL_DIR) $(1)/usr/libexec/rpcd
	$(INSTALL_BIN) ./package/yt-dlp-manager/files/rpcd-ytdlp $(1)/usr/libexec/rpcd/ytdlp
	$(INSTALL_DIR) $(1)/usr/share/rpcd/acl.d
	$(INSTALL_DATA) ./root/usr/share/rpcd/acl.d/luci-app-yt-dlp-manager.json $(1)/usr/share/rpcd/acl.d/luci-app-yt-dlp-manager.json
	$(INSTALL_DIR) $(1)/usr/share/luci/menu.d
	$(INSTALL_DATA) ./root/usr/share/luci/menu.d/luci-app-yt-dlp-manager.json $(1)/usr/share/luci/menu.d/luci-app-yt-dlp-manager.json
endef

$(eval $(call BuildPackage,$(PKG_NAME)))
