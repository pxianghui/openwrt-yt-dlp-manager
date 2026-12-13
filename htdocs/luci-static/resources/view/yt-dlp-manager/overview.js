'use strict';
'require view';

return view.extend({
	load: function() {
		return Promise.resolve();
	},

	render: function() {
		return E('div', { 'class': 'cbi-map' }, [
			E('h2', {}, _('yt-dlp 下载管理')),
			E('div', { 'class': 'alert-message warning' }, [
				E('strong', {}, _('项目正在开发中')),
				E('p', {}, _('当前版本仅包含 LuCI 软件包基础结构，下载任务后端尚未完成。请勿将此开发版本用于正式下载。'))
			]),
			E('p', {}, _('后续版本将提供任务创建、进度查看、取消任务、下载文件管理和 yt-dlp 设置。'))
		]);
	}
});
