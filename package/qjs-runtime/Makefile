include $(TOPDIR)/rules.mk

PKG_NAME:=qjs-runtime
PKG_VERSION:=2026.06.04
PKG_RELEASE:=1

PKG_SOURCE:=quickjs-2026-06-04.tar.xz
PKG_SOURCE_URL:=https://bellard.org/quickjs/
PKG_HASH:=b376e839b322978313d929fd20663b11ba58b75df5a46c126dd19ea2fa70ad2a
PKG_BUILD_DIR:=$(BUILD_DIR)/quickjs-2026-06-04
PKG_BUILD_PARALLEL:=1

PKG_LICENSE:=MIT
PKG_LICENSE_FILES:=LICENSE

include $(INCLUDE_DIR)/package.mk

HOST_MAKE_FLAGS := \
	$(MAKE_FLAGS) \
	CC="$(HOSTCC_NOCACHE)" \
	CFLAGS="$(HOST_CFLAGS) -D_GNU_SOURCE -DCONFIG_VERSION=\\\"2026-06-04\\\"" \
	CROSS_PREFIX="$(TARGET_CROSS)"

TARGET_MAKE_FLAGS := \
	$(MAKE_FLAGS) \
	CC="$(TARGET_CC)" \
	CFLAGS_OPT="$(TARGET_CFLAGS) -D_GNU_SOURCE -DCONFIG_VERSION=\\\"2026-06-04\\\"" \
	EXTRA_LIBS="-latomic" \
	QJSC=./host-qjsc

define Package/qjs-runtime
  SECTION:=lang
  CATEGORY:=Languages
  TITLE:=QuickJS JavaScript runtime for yt-dlp
  URL:=https://bellard.org/quickjs
  DEPENDS:=+libatomic
endef

define Package/qjs-runtime/description
  QuickJS JavaScript runtime executable (qjs) for yt-dlp YouTube EJS challenge solving.
endef

define Build/Compile
	$(INSTALL_DIR) $(PKG_BUILD_DIR)/.obj
	$(MAKE) $(PKG_JOBS) -C $(PKG_BUILD_DIR) $(HOST_MAKE_FLAGS) host-qjsc
	$(MAKE) $(PKG_JOBS) -C $(PKG_BUILD_DIR) $(TARGET_MAKE_FLAGS) qjs
endef

define Package/qjs-runtime/install
	$(INSTALL_DIR) $(1)/usr/bin
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/qjs $(1)/usr/bin/qjs
endef

$(eval $(call BuildPackage,qjs-runtime))
