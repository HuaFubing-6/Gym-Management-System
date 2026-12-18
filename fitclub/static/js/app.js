/* =========================================================
   FitPulse 前端公共脚本
   - 统一 Ajax 请求（CSRF、JSON 解析、登录过期处理）
   - 通用弹窗（打开/关闭/表单填充/字段级错误展示）
   - 通用列表控制器（分页、搜索、局部刷新、删除确认）
   ========================================================= */
(function (window) {
    'use strict';

    const FP = window.FP = {};

    /* -------------------- 基础工具 -------------------- */
    FP.getCookie = function (name) {
        const match = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
        return match ? decodeURIComponent(match[2]) : '';
    };

    FP.escape = function (value) {
        if (value === null || value === undefined) return '';
        return String(value)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    };

    FP.toast = function (message, type) {
        const wrap = document.getElementById('toast-wrap');
        if (!wrap) return;
        const el = document.createElement('div');
        el.className = 'toast ' + (type === 'err' ? 'err' : 'ok');
        el.innerHTML = '<span>' + (type === 'err' ? '⚠' : '✓') + '</span><span>' + FP.escape(message) + '</span>';
        wrap.appendChild(el);
        setTimeout(function () {
            el.classList.add('out');
            setTimeout(function () { el.remove(); }, 250);
        }, 2600);
    };

    /* -------------------- 统一请求 -------------------- */
    FP.request = async function (url, options) {
        const opts = options || {};
        const headers = { 'X-Requested-With': 'XMLHttpRequest' };
        const token = FP.getCookie('csrftoken');
        if (token) headers['X-CSRFToken'] = token;
        let body = opts.body;
        if (opts.data) {
            if (opts.data instanceof FormData) {
                body = opts.data;
            } else {
                const params = new URLSearchParams();
                Object.keys(opts.data).forEach(function (k) { params.append(k, opts.data[k]); });
                body = params.toString();
                headers['Content-Type'] = 'application/x-www-form-urlencoded';
            }
        }
        const response = await fetch(url, {
            method: opts.method || 'GET',
            headers: headers,
            body: body,
            credentials: 'same-origin'
        });
        let json;
        try {
            json = await response.json();
        } catch (e) {
            throw new Error('服务返回了非 JSON 内容（HTTP ' + response.status + '）');
        }
        if (json && json.need_login) {
            FP.toast('登录已过期，正在跳转登录页…', 'err');
            setTimeout(function () { window.location.href = '/login/'; }, 800);
            throw new Error('need_login');
        }
        return json;
    };

    /* -------------------- 弹窗 -------------------- */
    FP.openModal = function (modal) {
        if (!modal) return;
        modal.classList.add('show');
        document.body.style.overflow = 'hidden';
    };

    FP.closeModal = function (modal) {
        if (!modal) return;
        modal.classList.remove('show');
        document.body.style.overflow = '';
    };

    FP.clearErrors = function (form) {
        form.querySelectorAll('.field-error').forEach(function (el) { el.textContent = ''; });
        form.querySelectorAll('.form-input, .file-input').forEach(function (el) { el.classList.remove('invalid'); });
    };

    FP.showErrors = function (form, errors) {
        FP.clearErrors(form);
        if (!errors || typeof errors !== 'object') {
            FP.toast(errors || '提交失败', 'err');
            return false;
        }
        let firstField = null;
        Object.keys(errors).forEach(function (field) {
            const box = form.querySelector('[data-error-for="' + field + '"]');
            const input = form.querySelector('[name="' + field + '"]');
            const message = Array.isArray(errors[field]) ? errors[field].join('；') : String(errors[field]);
            if (box) box.textContent = message;
            if (input) input.classList.add('invalid');
            if (!firstField) firstField = input || box;
        });
        if (errors.__all__) {
            const box = form.querySelector('[data-error-for="__all__"]');
            if (box) box.textContent = errors.__all__.join('；');
        }
        if (firstField && firstField.focus) firstField.focus();
        return true;
    };

    FP.fillForm = function (form, data) {
        Object.keys(data || {}).forEach(function (key) {
            const fields = form.querySelectorAll('[name="' + key + '"]');
            if (!fields.length) return;
            fields.forEach(function (field) {
                if (field.type === 'file') return;
                if (field.type === 'checkbox') {
                    field.checked = !!data[key];
                } else {
                    field.value = data[key] === null || data[key] === undefined ? '' : data[key];
                }
            });
        });
    };

    FP.resetForm = function (form) {
        form.reset();
        const idInput = form.querySelector('[name="id"]');
        if (idInput) idInput.value = '';
        FP.clearErrors(form);
        form.querySelectorAll('img.img-preview').forEach(function (img) {
            img.classList.remove('show');
            img.removeAttribute('src');
        });
    };

    /* 提交前前端校验：必填、手机号格式、数字范围、长度；返回是否通过 */
    FP.validateForm = function (form) {
        const errors = {};
        form.querySelectorAll('input, select, textarea').forEach(function (el) {
            if (!el.name || el.type === 'hidden' || el.type === 'file' || el.disabled) return;
            const field = el.closest('.field');
            const labelEl = field ? field.querySelector('label') : null;
            const label = labelEl ? labelEl.textContent.replace('*', '').trim() : el.name;
            const val = (el.value || '').trim();
            const push = function (msg) { (errors[el.name] = errors[el.name] || []).push(msg); };

            if (el.type === 'checkbox') {
                if (el.required && !el.checked) push('请勾选「' + label + '」');
                return;
            }
            if (el.required && !val) { push(label + '不能为空'); return; }
            if (!val) return;
            if ((el.name === 'phone' || el.name === 'member_phone') && !/^1[3-9]\d{9}$/.test(val)) {
                push('手机号格式不正确（1 开头 11 位）');
            }
            if (el.type === 'number') {
                const num = Number(val);
                if (isNaN(num)) {
                    push(label + '必须是数字');
                } else {
                    if (el.min !== '' && num < Number(el.min)) push(label + '不能小于 ' + el.min);
                    if (el.max !== '' && num > Number(el.max)) push(label + '不能大于 ' + el.max);
                }
            }
            if (el.maxLength > 0 && val.length > el.maxLength) push(label + '最多 ' + el.maxLength + ' 个字符');
            if (el.minLength > 0 && val.length < el.minLength) push(label + '至少 ' + el.minLength + ' 个字符');
            if (el.tagName === 'SELECT' && el.selectedOptions[0] && el.selectedOptions[0].disabled && el.required) {
                push('请选择' + label);
            }
        });
        const keys = Object.keys(errors);
        if (!keys.length) return true;
        FP.showErrors(form, errors);
        return false;
    };

    /* 提交表单：统一处理 ajax、字段错误、按钮禁用 */
    FP.submitForm = function (form, url, onSuccess) {
        return async function (event) {
            if (event) event.preventDefault();
            if (!FP.validateForm(form)) return;   // 前端先拦一道，错就不发请求
            const btn = form.querySelector('[type="submit"]');
            const oldText = btn ? btn.textContent : '';
            if (btn) { btn.disabled = true; btn.textContent = '提交中…'; }
            try {
                const res = await FP.request(url, { method: 'POST', data: new FormData(form) });
                if (res.status) {
                    FP.toast('保存成功', 'ok');
                    if (onSuccess) onSuccess(res.data || {});
                } else if (typeof res.error === 'object') {
                    if (!FP.showErrors(form, res.error)) FP.toast('请检查表单内容', 'err');
                } else {
                    FP.toast(res.error || '保存失败', 'err');
                }
            } catch (e) {
                if (e.message !== 'need_login') FP.toast(e.message || '网络异常', 'err');
            } finally {
                if (btn) { btn.disabled = false; btn.textContent = oldText; }
            }
        };
    };

    /* -------------------- 确认弹窗 -------------------- */
    FP.confirm = function (title, message, onOk) {
        const modal = document.getElementById('confirm-modal');
        if (!modal) { if (window.confirm(message)) onOk(); return; }
        modal.querySelector('.confirm-title').textContent = title || '请确认';
        modal.querySelector('.confirm-text').textContent = message || '';
        const okBtn = modal.querySelector('.confirm-ok');
        const newBtn = okBtn.cloneNode(true); // 清除上一次绑定
        okBtn.parentNode.replaceChild(newBtn, okBtn);
        FP.openModal(modal);
        newBtn.addEventListener('click', async function () {
            newBtn.disabled = true;
            try {
                await onOk();
            } finally {
                newBtn.disabled = false;
                FP.closeModal(modal);
            }
        });
    };

    /* -------------------- 分页渲染 -------------------- */
    FP.renderPager = function (box, meta, onGo) {
        if (!box || !meta) return;
        let buttons = '';
        buttons += '<button class="page-btn" data-page="' + (meta.page - 1) + '" ' + (meta.has_prev ? '' : 'disabled') + '>‹</button>';
        meta.numbers.forEach(function (n) {
            if (n === '...') {
                buttons += '<span class="page-gap">…</span>';
            } else {
                buttons += '<button class="page-btn ' + (n === meta.page ? 'current' : '') + '" data-page="' + n + '">' + n + '</button>';
            }
        });
        buttons += '<button class="page-btn" data-page="' + (meta.page + 1) + '" ' + (meta.has_next ? '' : 'disabled') + '>›</button>';
        box.innerHTML =
            '<span class="pager-info">共 <b>' + meta.total + '</b> 条 · 第 <b>' + meta.page + '</b> / ' + meta.total_pages + ' 页</span>' +
            '<div class="pager-btns">' + buttons + '</div>';
        box.querySelectorAll('.page-btn[data-page]').forEach(function (btn) {
            btn.addEventListener('click', function () {
                const page = parseInt(btn.dataset.page, 10);
                if (!btn.disabled && page >= 1 && page <= meta.total_pages && page !== meta.page) {
                    onGo(page);
                }
            });
        });
    };

    /* -------------------- 列表控制器 -------------------- */
    /**
     * cfg = {
     *   listUrl, saveUrl, deleteUrl, detailUrl,
     *   formEl, modalEl, titleEl,
     *   tbodyEl, pagerEl, emptyEl, countEl,
     *   buildRow(row), fillExtra(form,row), params(), afterLoad(data)
     * }
     */
    FP.listController = function (cfg) {
        const state = { page: 1, kw: '', extra: {} };
        const tbody = document.getElementById(cfg.tbodyEl || 'rows');
        const empty = cfg.emptyEl ? document.getElementById(cfg.emptyEl) : null;
        const countEl = cfg.countEl ? document.getElementById(cfg.countEl) : null;
        const form = cfg.formEl ? document.getElementById(cfg.formEl) : null;
        const modal = cfg.modalEl ? document.getElementById(cfg.modalEl) : null;
        const titleEl = cfg.titleEl ? document.getElementById(cfg.titleEl) : null;

        function currentParams() {
            const params = { page: state.page, kw: state.kw };
            const extra = cfg.params ? cfg.params() : {};
            Object.keys(extra).forEach(function (k) { params[k] = extra[k]; });
            return params;
        }

        async function load(page) {
            if (page) state.page = page;
            const params = currentParams();
            const qs = new URLSearchParams();
            Object.keys(params).forEach(function (k) { if (params[k] !== '' && params[k] !== null) qs.append(k, params[k]); });
            try {
                const res = await FP.request((cfg.listUrl) + '?' + qs.toString());
                if (!res.status) { FP.toast(res.error || '加载失败', 'err'); return; }
                render(res.data.rows, res.data.pager);
            } catch (e) {
                if (e.message !== 'need_login') FP.toast(e.message, 'err');
            }
        }

        function render(rows, pager) {
            if (rows.length === 0) {
                tbody.innerHTML = '';
                if (empty) empty.style.display = '';
            } else {
                if (empty) empty.style.display = 'none';
                tbody.innerHTML = rows.map(cfg.buildRow).join('');
            }
            if (countEl) countEl.textContent = pager.total;
            FP.renderPager(cfg.pagerEl ? document.getElementById(cfg.pagerEl) : null, pager, load);
            if (cfg.afterLoad) cfg.afterLoad(rows, pager);
        }

        /* 搜索 */
        if (cfg.searchEl) {
            const search = document.getElementById(cfg.searchEl);
            const submit = function (event) {
                if (event) event.preventDefault();
                state.kw = search.value.trim();
                load(1);
            };
            search.form && search.form.addEventListener('submit', submit);
            const btn = search.form && search.form.querySelector('[data-search-btn]');
            if (btn) btn.addEventListener('click', submit);
        }

        /* 新增 */
        document.querySelectorAll('[data-action="create"]').forEach(function (btn) {
            btn.addEventListener('click', async function () {
                if (!form) return;
                FP.resetForm(form);
                if (titleEl) titleEl.textContent = '新增' + (cfg.entity || '记录');
                if (cfg.beforeOpen) cfg.beforeOpen(form, null);
                FP.openModal(modal);
            });
        });

        /* 编辑（通过 detail 接口取原始值，保证与服务端一致） */
        tbody.addEventListener('click', async function (event) {
            const editBtn = event.target.closest('[data-action="edit"]');
            if (editBtn) {
                const id = editBtn.dataset.id;
                const res = await FP.request(cfg.detailUrl + '?id=' + id);
                if (!res.status) { FP.toast(res.error || '数据不存在', 'err'); return; }
                if (!form) return;
                FP.resetForm(form);
                form.querySelector('[name="id"]').value = id;
                FP.fillForm(form, res.data);
                if (titleEl) titleEl.textContent = '编辑' + (cfg.entity || '记录');
                if (cfg.beforeOpen) cfg.beforeOpen(form, res.data);
                FP.openModal(modal);
                return;
            }
            const delBtn = event.target.closest('[data-action="del"]');
            if (delBtn) {
                const id = delBtn.dataset.id;
                FP.confirm('删除确认', '删除「' + (delBtn.dataset.name || '该记录') + '」后不可恢复，确认继续？', async function () {
                    const res = await FP.request(cfg.deleteUrl, { method: 'POST', data: { id: id } });
                    if (res.status) {
                        FP.toast('已删除', 'ok');
                        load(state.page);
                    } else {
                        FP.toast(res.error || '删除失败', 'err');
                        throw new Error(res.error);
                    }
                });
            }
        });

        /* 表单提交 */
        if (form && cfg.saveUrl) {
            form.addEventListener('submit', FP.submitForm(form, cfg.saveUrl, function () {
                FP.closeModal(modal);
                load(form.querySelector('[name="id"]').value ? state.page : 1);
            }));
        }

        /* 关闭按钮 / 遮罩 */
        if (modal) {
            modal.querySelectorAll('[data-close]').forEach(function (el) {
                el.addEventListener('click', function () { FP.closeModal(modal); });
            });
            modal.addEventListener('click', function (event) {
                if (event.target === modal) FP.closeModal(modal);
            });
        }

        load(state.page);
        return { load: load, state: state };
    };

    /* -------------------- 图片上传预览 -------------------- */
    FP.bindImagePreview = function (input, preview) {
        if (!input || !preview) return;
        input.addEventListener('change', function () {
            const file = input.files && input.files[0];
            if (!file) return;
            const url = URL.createObjectURL(file);
            preview.src = url;
            preview.classList.add('show');
        });
    };

    /* -------------------- 全局交互 -------------------- */
    document.addEventListener('DOMContentLoaded', function () {
        // 下拉菜单
        document.querySelectorAll('.dropdown-toggle').forEach(function (toggle) {
            toggle.addEventListener('click', function (event) {
                event.preventDefault();
                event.stopPropagation();
                const parent = toggle.closest('.dropdown');
                document.querySelectorAll('.dropdown.open').forEach(function (other) {
                    if (other !== parent) other.classList.remove('open');
                });
                parent.classList.toggle('open');
            });
        });
        document.addEventListener('click', function () {
            document.querySelectorAll('.dropdown.open').forEach(function (el) { el.classList.remove('open'); });
        });

        // ESC 关闭弹窗
        document.addEventListener('keydown', function (event) {
            if (event.key === 'Escape') {
                document.querySelectorAll('.modal.show').forEach(function (modal) { FP.closeModal(modal); });
            }
        });

        // 带 data-modal-close 的按钮
        document.querySelectorAll('[data-modal-close]').forEach(function (btn) {
            btn.addEventListener('click', function () { FP.closeModal(btn.closest('.modal')); });
        });

        // 点击遮罩关闭弹窗
        document.querySelectorAll('.modal').forEach(function (modal) {
            modal.addEventListener('click', function (event) {
                if (event.target === modal) FP.closeModal(modal);
            });
        });

        // 图片预览通用绑定
        document.querySelectorAll('input[type="file"][data-preview]').forEach(function (input) {
            FP.bindImagePreview(input, document.getElementById(input.dataset.preview));
        });
    });
})(window);
