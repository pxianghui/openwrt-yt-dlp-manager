'use strict';
'require view';
'require rpc';
'require poll';
'require ui';
'require dom';

var callStatus = rpc.declare({
	object: 'ytdlp',
	method: 'status',
	expect: { '': {} }
});

var callServiceStatus = rpc.declare({
	object: 'ytdlp',
	method: 'service_status',
	expect: { '': {} }
});

var callServiceStart = rpc.declare({
	object: 'ytdlp',
	method: 'service_start',
	expect: { '': {} }
});

var callServiceStop = rpc.declare({
	object: 'ytdlp',
	method: 'service_stop',
	expect: { '': {} }
});

var callList = rpc.declare({
	object: 'ytdlp',
	method: 'list',
	params: [ 'limit' ],
	expect: { '': {} }
});

var callFiles = rpc.declare({
	object: 'ytdlp',
	method: 'files',
	params: [ 'limit' ],
	expect: { '': {} }
});

var callSettings = rpc.declare({
	object: 'ytdlp',
	method: 'settings',
	expect: { '': {} }
});

var callAdd = rpc.declare({
	object: 'ytdlp',
	method: 'add',
	params: [ 'url', 'mode', 'quality', 'audio_format', 'playlist', 'subtitles', 'thumbnail' ],
	expect: { '': {} }
});

var callCancel = rpc.declare({
	object: 'ytdlp',
	method: 'cancel',
	params: [ 'id' ],
	expect: { '': {} }
});

var callRemove = rpc.declare({
	object: 'ytdlp',
	method: 'remove',
	params: [ 'id' ],
	expect: { '': {} }
});

var callDeleteFile = rpc.declare({
	object: 'ytdlp',
	method: 'delete_file',
	params: [ 'name' ],
	expect: { '': {} }
});

var callLogs = rpc.declare({
	object: 'ytdlp',
	method: 'logs',
	params: [ 'id', 'offset' ],
	expect: { '': {} }
});

var callUpdateSettings = rpc.declare({
	object: 'ytdlp',
	method: 'update_settings',
	params: [ 'download_dir', 'max_concurrent', 'fragment_concurrency', 'webdav_port', 'webdav_path', 'proxy' ],
	expect: { '': {} }
});

function formatBytes(value) {
	var n = Number(value || 0);
	if (n < 1024)
		return n + ' B';
	if (n < 1048576)
		return (n / 1024).toFixed(1) + ' KB';
	if (n < 1073741824)
		return (n / 1048576).toFixed(1) + ' MB';
	return (n / 1073741824).toFixed(2) + ' GB';
}

function formatSpeed(value) {
	var n = Number(value);
	if (!isFinite(n) || n <= 0)
		return _('计算中');
	if (n >= 1048576)
		return (n / 1048576).toFixed(2) + ' MB/s';
	if (n >= 1024)
		return (n / 1024).toFixed(1) + ' KB/s';
	return n.toFixed(0) + ' B/s';
}

function formatEta(value) {
	var n = Number(value);
	if (!isFinite(n) || n < 0)
		return _('未知');
	n = Math.round(n);
	var hours = Math.floor(n / 3600);
	var minutes = Math.floor((n % 3600) / 60);
	var seconds = n % 60;
	if (hours > 0)
		return hours + _('小时') + minutes + _('分');
	if (minutes > 0)
		return minutes + _('分') + seconds + _('秒');
	return seconds + _('秒');
}

function statusLabel(status) {
	var labels = {
		queued: _('排队中'),
		running: _('下载中'),
		completed: _('已完成'),
		failed: _('失败'),
		cancelled: _('已取消')
	};
	return labels[status] || status || '-';
}

function option(value, label) {
	return E('option', { value: value }, label);
}

return view.extend({
	load: function() {
		return Promise.all([
			callStatus(),
			callList(100),
			callFiles(200),
			callSettings()
		]).catch(function(err) {
			return [
				{ error: err.message || String(err) },
				{ tasks: [] },
				{ files: [] },
				{ settings: {} }
			];
		});
	},

	render: function(data) {
		var self = this;
		var status = data[0] || {};
		var taskData = data[1] || {};
		var fileData = data[2] || {};
		var settingsData = data[3] || {};
		var tasksNode = E('tbody');
		var filesNode = E('tbody');
		var messageNode = E('div', { 'class': 'alert-message', 'style': 'display:none' });
		var statusNode = E('div');
		var root = E('div', { 'class': 'cbi-map', 'id': 'yt-dlp-manager-view' }, [
			E('h2', {}, _('yt-dlp 下载管理')),
			messageNode,
			statusNode,
			E('div', { 'class': 'cbi-section' }, [
				E('h3', {}, _('新建下载任务')),
				E('form', { 'id': 'yt-dlp-add-form' }, [
					E('div', { 'class': 'cbi-value' }, [
						E('label', { 'class': 'cbi-value-title', 'for': 'yt-dlp-url' }, _('视频或播放列表 URL')),
						E('div', { 'class': 'cbi-value-field' }, [
							E('input', {
								'type': 'url', 'id': 'yt-dlp-url', 'name': 'url',
								'class': 'cbi-input-text', 'style': 'width:100%',
								'placeholder': 'https://...', 'required': 'required'
							})
						])
					]),
					E('div', { 'class': 'cbi-value' }, [
						E('label', { 'class': 'cbi-value-title' }, _('下载类型')),
						E('div', { 'class': 'cbi-value-field' }, [
							E('select', { 'name': 'mode', 'class': 'cbi-input-select' }, [
								option('video', _('视频')),
								option('audio', _('提取音频'))
							]),
							E('select', { 'name': 'quality', 'class': 'cbi-input-select', 'style': 'margin-left:0.5em' }, [
								option('best', _('最佳画质')),
								option('1080', '1080p'),
								option('720', '720p'),
								option('480', '480p'),
								option('360', '360p')
							]),
							E('select', { 'name': 'audio_format', 'class': 'cbi-input-select', 'style': 'margin-left:0.5em' }, [
								option('mp3', 'MP3'),
								option('m4a', 'M4A'),
								option('opus', 'Opus')
							])
						])
					]),
					E('div', { 'class': 'cbi-value' }, [
						E('label', { 'class': 'cbi-value-title' }, _('附加选项')),
						E('div', { 'class': 'cbi-value-field' }, [
							E('label', { 'style': 'margin-right:1.2em' }, [
								E('input', { 'type': 'checkbox', 'name': 'playlist' }), ' ', _('下载整个播放列表')
							]),
							E('label', { 'style': 'margin-right:1.2em' }, [
								E('input', { 'type': 'checkbox', 'name': 'subtitles' }), ' ', _('下载字幕')
							]),
							E('label', {}, [
								E('input', { 'type': 'checkbox', 'name': 'thumbnail' }), ' ', _('下载封面')
							])
						])
					]),
					E('div', { 'class': 'cbi-page-actions' }, [
						E('button', { 'type': 'submit', 'class': 'cbi-button cbi-button-add' }, _('加入下载队列'))
					])
				])
			]),
			E('div', { 'class': 'cbi-section' }, [
				E('h3', {}, _('下载任务')),
				E('div', { 'id': 'yt-dlp-task-list' }, [
					E('table', { 'class': 'table' }, [
						E('thead', {}, E('tr', {}, [
							E('th', {}, _('任务')),
							E('th', {}, _('状态')),
							E('th', {}, _('进度')),
							E('th', {}, _('操作'))
						])),
						tasksNode
					])
				])
			]),
			E('div', { 'class': 'cbi-section' }, [
				E('h3', {}, _('下载文件')),
				E('table', { 'class': 'table' }, [
					E('thead', {}, E('tr', {}, [
						E('th', {}, _('文件名')),
						E('th', {}, _('大小')),
						E('th', {}, _('修改时间')),
						E('th', {}, _('操作'))
					])),
					filesNode
				])
			]),
			E('div', { 'class': 'cbi-section' }, [
				E('h3', {}, _('主服务控制')),
				E('div', { 'id': 'yt-dlp-service-controls', 'style': 'margin-bottom:1em' }, [
					E('span', { 'id': 'yt-dlp-service-state', 'style': 'margin-right:1em' }, _('正在检测服务状态…')),
					E('button', { 'id': 'yt-dlp-service-start', 'class': 'cbi-button cbi-button-action' }, _('启动服务')),
					' ',
					E('button', { 'id': 'yt-dlp-service-stop', 'class': 'cbi-button cbi-button-negative' }, _('停止服务'))
				]),
				E('h3', {}, _('服务设置')),
				E('form', { 'id': 'yt-dlp-settings-form' }, [
					E('div', { 'class': 'cbi-value' }, [
						E('label', { 'class': 'cbi-value-title', 'for': 'yt-dlp-dir' }, _('下载目录')),
						E('div', { 'class': 'cbi-value-field' }, [
							E('input', {
								'type': 'text', 'id': 'yt-dlp-dir', 'name': 'download_dir',
								'class': 'cbi-input-text', 'style': 'width:100%',
								'value': (settingsData.settings || {}).download_dir || '/mnt/yt-dlp'
							}),
							E('div', { 'class': 'cbi-value-description' }, _('必须是 /mnt 或 /media 下已经挂载且可写的存储目录；插件不会自动在闪存上创建下载目录。'))
						])
					]),
					E('div', { 'class': 'cbi-value' }, [
						E('label', { 'class': 'cbi-value-title', 'for': 'yt-dlp-webdav-port' }, _('WebDAV 服务端口')),
						E('div', { 'class': 'cbi-value-field' }, [
							E('input', {
								'type': 'number', 'id': 'yt-dlp-webdav-port', 'name': 'webdav_port',
								'class': 'cbi-input-text', 'min': '1', 'max': '65535', 'step': '1',
								'style': 'width:12em',
								'value': String((settingsData.settings || {}).webdav_port || 5000)
							}),
							E('div', { 'class': 'cbi-value-description' }, _('此端口用于 WebDAV 服务；URI 路径与路由器文件系统路径分开设置。'))
						])
					]),
					E('div', { 'class': 'cbi-value' }, [
						E('label', { 'class': 'cbi-value-title', 'for': 'yt-dlp-webdav-path' }, _('WebDAV 目录访问路径')),
						E('div', { 'class': 'cbi-value-field' }, [
							E('input', {
								'type': 'text', 'id': 'yt-dlp-webdav-path', 'name': 'webdav_path',
								'class': 'cbi-input-text', 'style': 'width:100%',
								'placeholder': '/yt-dlp/',
								'value': (settingsData.settings || {}).webdav_path || ''
							}),
							E('div', { 'class': 'cbi-value-description' }, _('填写 WebDAV 实际公开的目录 URI，例如 /yt-dlp/。留空时自动使用下载目录的最后一级名称；这不是 /mnt/... 形式的磁盘路径。'))
						])
					]),
					E('div', { 'class': 'cbi-value' }, [
						E('label', { 'class': 'cbi-value-title', 'for': 'yt-dlp-concurrency' }, _('最大并发任务数')),
						E('div', { 'class': 'cbi-value-field' }, [
							E('select', { 'id': 'yt-dlp-concurrency', 'name': 'max_concurrent', 'class': 'cbi-input-select' }, [
								option('1', '1'), option('2', '2'), option('3', '3')
							])
						])
					]),
					E('div', { 'class': 'cbi-value' }, [
						E('label', { 'class': 'cbi-value-title', 'for': 'yt-dlp-fragment-concurrency' }, _('最大分片并发数')),
						E('div', { 'class': 'cbi-value-field' }, [
							E('select', { 'id': 'yt-dlp-fragment-concurrency', 'name': 'fragment_concurrency', 'class': 'cbi-input-select' }, [
								option('1', '1'), option('2', '2'), option('3', '3'), option('4', '4')
							]),
							E('div', { 'class': 'cbi-value-description' }, _('控制同一个 HLS/DASH 任务同时下载的分片数，与并发任务数不同。建议先使用 3。'))
						])
					]),
					E('div', { 'class': 'cbi-value' }, [
						E('label', { 'class': 'cbi-value-title' }, _('网站 Cookies')),
						E('div', { 'class': 'cbi-value-field' }, [
							E('div', { 'class': 'cbi-value-description' }, _('可选：通过 WinSCP 将 Netscape 格式 Cookie 文件上传为 /etc/yt-dlp-manager/cookies.txt，并执行 chmod 600。兼容旧文件 youtube-cookies.txt。文件可能包含多个网站的登录凭据，请勿分享或提交到 GitHub。'))
						])
					]),
					E('div', { 'class': 'cbi-value' }, [
						E('label', { 'class': 'cbi-value-title', 'for': 'yt-dlp-proxy' }, _('下载代理')),
						E('div', { 'class': 'cbi-value-field' }, [
							E('input', {
								'type': 'text', 'id': 'yt-dlp-proxy', 'name': 'proxy',
								'class': 'cbi-input-text', 'style': 'width:100%',
								'placeholder': 'http://127.0.0.1:7890',
								'value': (settingsData.settings || {}).proxy || ''
							}),
							E('div', { 'class': 'cbi-value-description' }, _('留空表示不使用代理；支持 HTTP、HTTPS 和 SOCKS5。'))
						])
					]),
					E('div', { 'class': 'cbi-page-actions' }, [
						E('button', { 'type': 'submit', 'class': 'cbi-button cbi-button-save' }, _('保存设置'))
					])
				])
			])
		]);

		function setMessage(message, isError) {
			dom.content(messageNode, message);
			messageNode.style.display = message ? '' : 'none';
			messageNode.className = isError ? 'alert-message error' : 'alert-message success';
		}

		function renderStatus(value) {
			var yt = value.yt_dlp || {};
			var ff = value.ffmpeg || {};
			var fp = value.ffprobe || {};
			var qjs = value.quickjs || {};
			var requests = value.requests || {};
			var urllib3 = value.urllib3 || {};
			var cookies = value.cookies || {};
			var storage = value.storage || {};
			var counts = value.counts || {};
			var webdav = value.webdav || {};
			var checking = !!value.version_checking;
			var storageText = storage.ready ?
				(_('已就绪：') + (storage.path || '') + '，剩余 ' + formatBytes(storage.free_bytes)) :
				(_('未就绪：') + (storage.reason || _('请检查挂载目录')));
			var cookieText = !cookies.configured ? _('未配置（可选）') :
				(cookies.safe ? _('已配置，文件格式和权限正常（登录有效性未验证）') : _('已配置但不安全：') + (cookies.reason || ''));
			var detectionText = checking ? _('检测中') : _('未检测到');
			dom.content(statusNode, E('div', { 'class': 'cbi-section' }, [
				E('h3', {}, _('运行环境与存储状态')),
				E('p', {}, [
					_('yt-dlp：'), yt.installed ? _('已安装 ') + (yt.version || '') : detectionText,
					'　|　', _('QuickJS：'), qjs.installed ? _('可用') : (checking ? detectionText : _('未安装')),
					'　|　', _('Requests：'), requests.installed ? (requests.version || _('已安装')) : detectionText
				]),
				E('p', {}, [
					_('urllib3：'), urllib3.installed ? (urllib3.version || _('已安装')) : detectionText,
					'　|　', _('FFmpeg：'), ff.installed ? _('已安装') : detectionText,
					'　|　', _('ffprobe：'), fp.installed ? _('已安装') : detectionText
				]),
				E('p', {}, _('网站 Cookies：') + cookieText),
				E('p', {}, _('下载存储：') + storageText),
				E('p', {}, _('WebDAV：') + (webdav.ready ?
					(webdav.base_url || '') : (webdav.reason || _('未配置或不可用')))),
				E('p', {}, _('任务统计：排队 ') + (counts.queued || 0) +
					_('，下载中 ') + (counts.running || 0) +
					_('，完成 ') + (counts.completed || 0) +
					_('，失败 ') + (counts.failed || 0)),
				E('p', { 'class': 'cbi-value-description' }, _('说明：FFmpeg/ffprobe 可用于合并分离的音视频流、音频提取及部分 HLS 场景；未安装时，某些网站只能下载同时包含音视频的合并格式。'))
			]));
		}

		function openTaskLogs(task) {
			var pre = E('pre', {
				'style': 'white-space:pre-wrap;max-height:60vh;overflow:auto;word-break:break-word'
			});
			var state = E('p', { 'style': 'opacity:.75' }, _('正在读取日志…'));
			var offset = 0;
			var stopped = false;
			var requestPending = false;
			var timer = null;
			var terminalEmptyReads = 0;

			function stopPolling() {
				if (stopped)
					return;
				stopped = true;
				if (timer !== null) {
					clearTimeout(timer);
					timer = null;
				}
			}

			function scheduleNext(delay) {
				if (stopped || timer !== null)
					return;
				timer = setTimeout(function() {
					timer = null;
					if (!document.body.contains(pre)) {
						stopPolling();
						return;
					}
					fetchNext();
				}, delay);
			}

			function fetchNext() {
				if (stopped || requestPending)
					return;
				requestPending = true;
				return callLogs(task.id, offset).then(function(result) {
					if (result.error) {
						state.textContent = _('读取日志失败：') + result.error;
						scheduleNext(3000);
						return;
					}

					if (result.reset) {
						pre.textContent = '';
						offset = 0;
						terminalEmptyReads = 0;
					}

					var follow = (pre.scrollHeight - pre.scrollTop - pre.clientHeight) < 40;
					if (result.logs) {
						pre.appendChild(document.createTextNode(result.logs));
						terminalEmptyReads = 0;
					}

					var nextOffset = Number(result.next_offset);
					if (isFinite(nextOffset) && nextOffset >= 0)
						offset = nextOffset;

					if (follow)
						pre.scrollTop = pre.scrollHeight;

					var terminal = !!result.terminal;
					var size = Number(result.size);
					var caughtUp = !isFinite(size) || offset >= size;
					if (terminal && caughtUp && !result.logs) {
						terminalEmptyReads++;
					}
					else {
						terminalEmptyReads = 0;
					}

					if (terminal && caughtUp && terminalEmptyReads >= 2) {
						state.textContent = _('任务已结束') + ' · ' +
							new Date((result.updated_at || Math.floor(Date.now() / 1000)) * 1000).toLocaleTimeString();
						stopPolling();
						return;
					}

					state.textContent = (terminal ? _('任务已结束，正在读取剩余日志…') : _('实时更新中')) +
						' · ' + new Date((result.updated_at || Math.floor(Date.now() / 1000)) * 1000).toLocaleTimeString();
					scheduleNext(terminal ? 500 : 2000);
				}).catch(function(err) {
					state.textContent = _('日志更新失败：') + (err.message || err);
					scheduleNext(3000);
				}).finally(function() {
					requestPending = false;
				});
			}

			ui.showModal(_('任务日志'), [
				state,
				pre,
				E('div', { 'class': 'right' }, [
					E('button', {
						'class': 'cbi-button',
						'click': function() {
							stopPolling();
							ui.hideModal();
						}
					}, _('关闭'))
				])
			]);
			fetchNext();
		}

		function renderTasks(items) {
			var rows = [];
			(items || []).forEach(function(task) {
				var percent = Math.max(0, Math.min(100, Number(task.progress || 0)));
				var info = task.filename || task.url || task.id;
				var progressText = percent.toFixed(1) + '%';
				if (task.total_bytes)
					progressText += ' (' + formatBytes(task.downloaded_bytes) + ' / ' + formatBytes(task.total_bytes) + ')';
				if (task.status === 'running') {
					progressText += ' · ' + _('速度 ') + formatSpeed(task.speed);
					if (task.eta !== '' && task.eta != null)
						progressText += ' · ' + _('剩余 ') + formatEta(task.eta);
				}
				var actions = [];
				if (task.status === 'queued' || task.status === 'running') {
					actions.push(E('button', {
						'class': 'cbi-button cbi-button-negative',
						'click': function() {
							callCancel(task.id).then(function(result) {
								setMessage(result.error || _('已发送取消请求'), !!result.error);
								refresh();
							}).catch(function(err) {
								setMessage(err.message || String(err), true);
							});
						}
					}, _('取消')));
				}
				else {
					actions.push(E('button', {
						'class': 'cbi-button cbi-button-remove',
						'click': function() {
							callRemove(task.id).then(function(result) {
								setMessage(result.error || _('任务记录已删除'), !!result.error);
								refresh();
							}).catch(function(err) {
								setMessage(err.message || String(err), true);
							});
						}
					}, _('删除记录')));
				}
				actions.push(E('button', {
					'class': 'cbi-button',
					'style': 'margin-left:0.4em',
					'click': function() {
						openTaskLogs(task);
					}
				}, _('日志')));
				rows.push(E('tr', {}, [
					E('td', {}, [
						E('div', {}, (function() {
							var completed = task.status === 'completed';
							var link = {
								'href': completed ? (task.download_dir_url || '#') : '#',
								'target': completed && task.download_dir_url ? '_blank' : '_self',
								'click': function(ev) {
									if (completed) {
										if (!task.download_dir_url) {
											ev.preventDefault();
											setMessage(_('下载任务已完成，但 WebDAV 下载目录当前不可用。请检查 WebDAV 服务、端口和下载目录挂载。'), true);
										}
										return;
									}
									ev.preventDefault();
									openTaskLogs(task);
								}
							};
							if (completed && task.download_dir_url)
								link.rel = 'noopener noreferrer';
							return E('a', link, info);
						})()),
						E('small', { 'style': 'word-break:break-all;opacity:.7' }, task.url || ''),
						task.error ? E('div', { 'class': 'error' }, task.error) : ''
					]),
					E('td', {}, statusLabel(task.status)),
					E('td', {}, [
						E('progress', { 'max': 100, 'value': percent, 'style': 'width:9em;max-width:100%' }),
						E('div', {}, progressText)
					]),
					E('td', {}, actions)
				]));
			});
			if (!rows.length)
				rows.push(E('tr', {}, E('td', { 'colspan': 4 }, _('暂无下载任务'))));
			dom.content(tasksNode, rows);
		}

		function renderFiles(items) {
			var rows = [];
			(items || []).forEach(function(file) {
				rows.push(E('tr', {}, [
					E('td', { 'style': 'word-break:break-all' }, file.name),
					E('td', {}, formatBytes(file.size)),
					E('td', {}, new Date(file.modified * 1000).toLocaleString()),
					E('td', {}, E('button', {
						'class': 'cbi-button cbi-button-remove',
						'click': function() {
							if (!confirm(_('确定删除文件？') + '\n' + file.name))
								return;
							callDeleteFile(file.name).then(function(result) {
								setMessage(result.error || _('文件已删除'), !!result.error);
								refresh();
							}).catch(function(err) {
								setMessage(err.message || String(err), true);
							});
						}
					}, _('删除')))
				]));
			});
			if (!rows.length)
				rows.push(E('tr', {}, E('td', { 'colspan': 4 }, _('目录中暂无文件，或下载目录尚未挂载'))));
			dom.content(filesNode, rows);
		}

		var statusRefreshPending = false;
		var taskRefreshPending = false;
		var fileRefreshPending = false;

		function refreshStatus() {
			if (statusRefreshPending)
				return Promise.resolve();
			statusRefreshPending = true;
			return callStatus().then(function(result) {
				if (result && !result.error)
					renderStatus(result);
				else if (result && result.error)
					setMessage(_('读取运行状态失败：') + result.error, true);
			}).catch(function(err) {
				setMessage(_('读取运行状态失败：') + (err.message || err), true);
			}).finally(function() {
				statusRefreshPending = false;
			});
		}

		function refreshTasks() {
			if (taskRefreshPending)
				return Promise.resolve();
			taskRefreshPending = true;
			return callList(100).then(function(result) {
				if (result && !result.error)
					renderTasks(result.tasks);
				else if (result && result.error)
					setMessage(_('读取任务列表失败：') + result.error, true);
			}).catch(function(err) {
				setMessage(_('读取任务列表失败：') + (err.message || err), true);
			}).finally(function() {
				taskRefreshPending = false;
			});
		}

		function refreshFiles() {
			if (fileRefreshPending)
				return Promise.resolve();
			fileRefreshPending = true;
			return callFiles(200).then(function(result) {
				if (result && !result.error)
					renderFiles(result.files);
				else if (result && result.error)
					setMessage(_('读取文件列表失败：') + result.error, true);
			}).catch(function(err) {
				setMessage(_('读取文件列表失败：') + (err.message || err), true);
			}).finally(function() {
				fileRefreshPending = false;
			});
		}

		function refresh() {
			return Promise.all([refreshStatus(), refreshTasks(), refreshFiles()]);
		}

		var addForm = root.querySelector('#yt-dlp-add-form');
		addForm.addEventListener('submit', function(ev) {
			ev.preventDefault();
			var fields = addForm.elements;
			var submit = addForm.querySelector('button[type=submit]');
			submit.disabled = true;
			callAdd(
				fields.url.value.trim(),
				fields.mode.value,
				fields.quality.value,
				fields.audio_format.value,
				fields.playlist.checked,
				fields.subtitles.checked,
				fields.thumbnail.checked
			).then(function(result) {
				if (result.error) {
					setMessage(result.error, true);
					return;
				}
				fields.url.value = '';
				setMessage(_('任务已加入队列。关闭浏览器不会中断下载。'), false);
				refresh();
			}).catch(function(err) {
				setMessage(err.message || String(err), true);
			}).finally(function() {
				submit.disabled = false;
			});
		});

		var serviceStateNode = root.querySelector('#yt-dlp-service-state');
		var serviceStartButton = root.querySelector('#yt-dlp-service-start');
		var serviceStopButton = root.querySelector('#yt-dlp-service-stop');

		function refreshServiceStatus() {
			return callServiceStatus().then(function(result) {
				var running = !!(result && result.running);
				serviceStateNode.textContent = running ? _('主服务：运行中') : _('主服务：已停止');
				serviceStartButton.disabled = running;
				serviceStopButton.disabled = !running;
			}).catch(function(err) {
				serviceStateNode.textContent = _('主服务状态读取失败：') + (err.message || err);
			});
		}

		function controlService(action) {
			var button = action === 'start' ? serviceStartButton : serviceStopButton;
			button.disabled = true;
			var call = action === 'start' ? callServiceStart : callServiceStop;
			call().then(function(result) {
				if (result.error) {
					setMessage(result.error, true);
					return;
				}
				setMessage(action === 'start' ? _('主服务启动命令已执行') : _('主服务停止命令已执行'), false);
				return refreshServiceStatus();
			}).catch(function(err) {
				setMessage(err.message || String(err), true);
			}).finally(function() {
				refreshServiceStatus();
			});
		}

		serviceStartButton.addEventListener('click', function() {
			controlService('start');
		});
		serviceStopButton.addEventListener('click', function() {
			controlService('stop');
		});
		refreshServiceStatus();

		var settingsForm = root.querySelector('#yt-dlp-settings-form');
		var concurrency = settingsForm.elements.max_concurrent;
		concurrency.value = String((settingsData.settings || {}).max_concurrent || 1);
		settingsForm.elements.fragment_concurrency.value = String((settingsData.settings || {}).fragment_concurrency || 3);
		settingsForm.elements.webdav_port.value = String((settingsData.settings || {}).webdav_port || 5000);
		settingsForm.elements.webdav_path.value = (settingsData.settings || {}).webdav_path || '';
		settingsForm.addEventListener('submit', function(ev) {
			ev.preventDefault();
			var fields = settingsForm.elements;
			var submit = settingsForm.querySelector('button[type=submit]');
			submit.disabled = true;
			callUpdateSettings(
				fields.download_dir.value.trim(),
				Number(fields.max_concurrent.value),
				Number(fields.fragment_concurrency.value),
				Number(fields.webdav_port.value),
				fields.webdav_path.value.trim(),
				fields.proxy.value.trim()
			).then(function(result) {
				if (result.error) {
					setMessage(result.error, true);
					return;
				}
				var saved = result.settings || {};
				fields.download_dir.value = saved.download_dir || fields.download_dir.value;
				fields.max_concurrent.value = String(saved.max_concurrent || 1);
				fields.fragment_concurrency.value = String(saved.fragment_concurrency || 3);
				fields.webdav_port.value = String(saved.webdav_port || 5000);
				fields.webdav_path.value = saved.webdav_path || '';
				fields.proxy.value = saved.proxy || '';
				setMessage(_('设置已保存并已从后台重新读取'), false);
				refresh();
			}).catch(function(err) {
				setMessage(err.message || String(err), true);
			}).finally(function() {
				submit.disabled = false;
			});
		});

		renderStatus(status);
		renderTasks(taskData.tasks);
		renderFiles(fileData.files);
		if (status.error)
			setMessage(_('页面已加载，但读取后台状态失败：') + status.error, true);

		var viewWasMounted = false;
		var taskPollFn, statusPollFn, filesPollFn;

		function stopViewPolling() {
			if (taskPollFn)
				poll.remove(taskPollFn);
			if (statusPollFn)
				poll.remove(statusPollFn);
			if (filesPollFn)
				poll.remove(filesPollFn);
		}

		function viewIsActive() {
			if (document.documentElement.contains(root)) {
				viewWasMounted = true;
				return true;
			}

			// LuCI may invoke the first poll tick before attaching the node returned
			// by render(). Do not unregister during this initial mount window.
			if (viewWasMounted)
				stopViewPolling();

			return false;
		}

		taskPollFn = function() {
			return viewIsActive() ? refreshTasks() : undefined;
		};
		statusPollFn = function() {
			return viewIsActive() ? Promise.all([refreshStatus(), refreshServiceStatus()]) : undefined;
		};
		filesPollFn = function() {
			return viewIsActive() ? refreshFiles() : undefined;
		};

		// Active downloads: one small SQLite read every 2s. Device metrics and
		// storage listing are deliberately slower to limit load on low-end routers.
		poll.add(taskPollFn, 2);
		poll.add(statusPollFn, 15);
		poll.add(filesPollFn, 30);
		if (!poll.active())
			poll.start();

		return root;
	}
});
