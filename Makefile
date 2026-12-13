include $(TOPDIR)/rules.mk

LUCI_TITLE:=LuCI support for yt-dlp Manager
LUCI_DEPENDS:=+luci-base +rpcd
LUCI_PKGARCH:=all
PKG_NAME:=luci-app-yt-dlp-manager
PKG_VERSION:=0.1.0
PKG_RELEASE:=1

include $(INCLUDE_DIR)/package.mk

define Package/$(PKG_NAME)
  SECTION:=luci
  CATEGORY:=LuCI
  SUBMENU:=Applications
  TITLE:=$(LUCI_TITLE)
  DEPENDS:=$(LUCI_DEPENDS)
  PKGARCH:=$(LUCI_PKGARCH)
endef

define Package/$(PKG_NAME)/description
  A secure LuCI task manager for yt-dlp downloads.
  The yt-dlp executable is provided by the target distribution or a separately
  installed package; it is intentionally not bundled into this LuCI package.
endef

define Build/Compile
endef

define Package/$(PKG_NAME)/install
	$(INSTALL_DIR) $(1)/www/luci-static/resources/view/yt-dlp-manager
	$(INSTALL_DATA) ./htdocs/luci-static/resources/view/yt-dlp-manager/*.js $(1)/www/luci-static/resources/view/yt-dlp-manager/
	$(INSTALL_DIR) $(1)/etc/uci-defaults
	$(INSTALL_BIN) ./root/etc/uci-defaults/90-yt-dlp-manager $(1)/etc/uci-defaults/90-yt-dlp-manager
	$(INSTALL_DIR) $(1)/etc/config
	$(INSTALL_CONF) ./root/etc/config/yt-dlp-manager $(1)/etc/config/yt-dlp-manager
	$(INSTALL_DIR) $(1)/usr/share/rpcd/acl.d
	$(INSTALL_DATA) ./root/usr/share/rpcd/acl.d/luci-app-yt-dlp-manager.json $(1)/usr/share/rpcd/acl.d/luci-app-yt-dlp-manager.json
	$(INSTALL_DIR) $(1)/usr/share/luci/menu.d
	$(INSTALL_DATA) ./root/usr/share/luci/menu.d/luci-app-yt-dlp-manager.json $(1)/usr/share/luci/menu.d/luci-app-yt-dlp-manager.json
endef

$(eval $(call BuildPackage,$(PKG_NAME)))
