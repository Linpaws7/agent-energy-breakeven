import ctypes
import platform
import time

PWH_TO_JOULES = 3.6e-9


class _WindowsRaplReader:
    """Read Intel RAPL cumulative energy counters via Windows PDH Energy Meter API."""

    _PATHS = {
        'pkg_j': r'\Energy Meter(RAPL_Package0_PKG)\Energy',
        'pp0_j': r'\Energy Meter(RAPL_Package0_PP0)\Energy',
        'pp1_j': r'\Energy Meter(RAPL_Package0_PP1)\Energy',
        'dram_j': r'\Energy Meter(RAPL_Package0_DRAM)\Energy',
    }

    def __init__(self):
        from ctypes import wintypes

        class _PDH_VAL(ctypes.Structure):
            _fields_ = [('CStatus', wintypes.DWORD), ('doubleValue', ctypes.c_double)]

        self._wintypes = wintypes
        self._val_cls = _PDH_VAL
        self._fmt_double = 0x00000200
        self._pdh = ctypes.WinDLL('pdh.dll')
        self._query = wintypes.HANDLE()
        if self._pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._query)) != 0:
            raise RuntimeError('PdhOpenQueryW failed')

        self._handles = {}
        for key, path in self._PATHS.items():
            hc = wintypes.HANDLE()
            if self._pdh.PdhAddEnglishCounterW(self._query, path, 0, ctypes.byref(hc)) == 0:
                self._handles[key] = hc
        if 'pkg_j' not in self._handles:
            self.close()
            raise RuntimeError('RAPL_Package0_PKG PDH counter unavailable')


        first = self.read_raw()
        time.sleep(0.05)
        second = self.read_raw()
        self.supported = {
            k: (first.get(k) is not None and second.get(k) is not None and (second[k] > first[k] or k == 'pkg_j'))
            for k in self._PATHS
        }

        for k in ('pp0_j', 'pp1_j', 'dram_j'):
            if first.get(k) == 0.0 and second.get(k) == 0.0:
                self.supported[k] = False
            elif first.get(k) is not None and second.get(k) is not None:
                self.supported[k] = True

    def read_raw(self):
        if self._pdh.PdhCollectQueryData(self._query) != 0:
            return {}
        out = {}
        for key, hc in self._handles.items():
            val = self._val_cls()
            rc = self._pdh.PdhGetFormattedCounterValue(hc, self._fmt_double, None, ctypes.byref(val))
            out[key] = val.doubleValue * PWH_TO_JOULES if (rc == 0 and val.CStatus == 0) else None
        return out

    def read(self):
        raw = self.read_raw()
        return {k: (raw.get(k) if self.supported.get(k) else None) for k in self._PATHS}

    def close(self):
        if getattr(self, '_query', None):
            try:
                self._pdh.PdhCloseQuery(self._query)
            except Exception:
                pass
            self._query = None


class Meter:
    """Measure wall-clock time and available hardware energy counters without extrapolating missing domains."""

    ENERGY_KEYS = ('pkg_j', 'pp0_j', 'pp1_j', 'dram_j', 'nvml_gpu_j')

    def __init__(self, gpu_index=None, enable_rapl=True):
        self.nv = self.handle = None
        self.rapl = None
        self.idle_pkg_w = None
        self.info = {
            'scope': 'wall-clock only',
            'gpu_index': gpu_index,
            'rapl_enabled': False,
            'nvml_enabled': False,
            'supported_counters': [],
            'unsupported_counters': list(self.ENERGY_KEYS),
            'excludes': [],
        }

        if enable_rapl and platform.system() == 'Windows':
            try:
                self.rapl = _WindowsRaplReader()
                self.info['rapl_enabled'] = True
                self.info['rapl_backend'] = 'Windows PDH Energy Meter (Intel RAPL)'
                self.info['rapl_supported'] = dict(self.rapl.supported)
            except Exception as exc:
                self.info['rapl_unavailable'] = str(exc)

        if gpu_index is not None:
            try:
                import pynvml as nv
                nv.nvmlInit()
                self.nv = nv
                self.handle = nv.nvmlDeviceGetHandleByIndex(gpu_index)
                name = nv.nvmlDeviceGetName(self.handle)
                self.info['nvml_gpu'] = name.decode() if isinstance(name, bytes) else name
                nv.nvmlDeviceGetTotalEnergyConsumption(self.handle)
                self.info['nvml_enabled'] = True
            except Exception as exc:
                self.info['nvml_unavailable'] = str(exc)
                self.handle = None

        supported = []
        if self.rapl is not None:
            supported.extend(k for k, ok in self.rapl.supported.items() if ok)
        if self.handle is not None:
            supported.append('nvml_gpu_j')
        self.info['supported_counters'] = supported
        self.info['unsupported_counters'] = [k for k in self.ENERGY_KEYS if k not in supported]

        if self.rapl is not None and self.handle is not None:
            self.info['scope'] = (
                'Windows EMI/PDH Intel RAPL package counters (PKG=CPU+iGPU+uncore, PP0=cores, PP1=iGPU) '
                'plus selected NVIDIA GPU board NVML counter (not whole-system AC energy)'
            )
        elif self.rapl is not None:
            self.info['scope'] = (
                'Windows EMI/PDH Intel RAPL package counters (PKG=CPU+iGPU+uncore, PP0=cores, PP1=iGPU). '
                'Excludes DRAM (if unsupported), display, storage, motherboard VRMs, and wall-plug losses; '
                'not whole-system AC energy.'
            )
        elif self.handle is not None:
            self.info['scope'] = 'selected NVIDIA GPU board cumulative energy counter (not total system)'

        self.info['excludes'] = [
            c for c in ('dram_j', 'nvml_gpu_j') if c not in supported
        ] + ['display', 'storage', 'motherboard_vrms', 'ac_dc_psu_losses']

    def _snapshot(self):
        snap = {k: None for k in self.ENERGY_KEYS}
        if self.rapl is not None:
            snap.update(self.rapl.read())
        if self.handle is not None:
            try:
                snap['nvml_gpu_j'] = self.nv.nvmlDeviceGetTotalEnergyConsumption(self.handle) / 1000.0
            except Exception:
                snap['nvml_gpu_j'] = None
        return snap

    def _delta(self, before, after, elapsed):
        out = {}
        for k in self.ENERGY_KEYS:
            b, a = before.get(k), after.get(k)
            out[k] = (a - b) if (b is not None and a is not None and a >= b) else None
        if out.get('pkg_j') is not None and self.idle_pkg_w is not None:
            out['pkg_net_j'] = out['pkg_j'] - self.idle_pkg_w * elapsed
        else:
            out['pkg_net_j'] = None
        return out

    def measure(self, fn):
        """Run fn once and return (value, error, seconds, energy_dict)."""
        before = self._snapshot()
        start = time.perf_counter_ns()
        value, error = None, None
        try:
            value = fn()
        except Exception as exc:
            error = f'{type(exc).__name__}: {exc}'
        elapsed = (time.perf_counter_ns() - start) / 1e9
        after = self._snapshot()
        return value, error, elapsed, self._delta(before, after, elapsed)

    def measure_batched(self, fn, min_seconds=0.25, max_repeats=10000, warmup=50):
        """Measure a short deterministic fn by running an initial check plus a calibrated batch above counter resolution."""
        value, error, single_s, single_e = self.measure(fn)
        if error is not None:
            return None, error, single_s, single_e, {'repeats': 1, 'batch_seconds': single_s, 'batch_pkg_j': single_e.get('pkg_j')}

        if self.rapl is None and self.handle is None:
            return value, None, single_s, single_e, {'repeats': 1, 'batch_seconds': single_s, 'batch_pkg_j': None}

        for _ in range(warmup):
            fn()

        repeats = max(200, min(max_repeats, int(min_seconds / max(single_s, 1e-5))))
        before = self._snapshot()
        start = time.perf_counter_ns()
        for _ in range(repeats):
            fn()
        batch_s = (time.perf_counter_ns() - start) / 1e9
        after = self._snapshot()

        if batch_s < min_seconds * 0.5 and repeats < max_repeats:
            repeats = min(max_repeats, repeats * 4)
            before = self._snapshot()
            start = time.perf_counter_ns()
            for _ in range(repeats):
                fn()
            batch_s = (time.perf_counter_ns() - start) / 1e9
            after = self._snapshot()

        batch_e = self._delta(before, after, batch_s)
        amortized_e = {
            k: (v / repeats if v is not None else None)
            for k, v in batch_e.items()
        }
        return value, None, batch_s / repeats, amortized_e, {
            'repeats': repeats,
            'single_seconds': single_s,
            'batch_seconds': batch_s,
            'batch_pkg_j': batch_e.get('pkg_j'),
            'batch_pkg_net_j': batch_e.get('pkg_net_j'),
        }

    def measure_idle(self, seconds=4.0):
        """Measure idle baseline power over a quiet sleep window."""
        _, _, elapsed, energy = self.measure(lambda: time.sleep(seconds))
        rates = {}
        for k in ('pkg_j', 'pp0_j', 'pp1_j', 'nvml_gpu_j'):
            rates[k.replace('_j', '_w')] = (energy[k] / elapsed) if (energy.get(k) is not None and elapsed > 0) else None
        return {'seconds': elapsed, 'energy': energy, 'power_w': rates}

    def close(self):
        if self.rapl is not None:
            self.rapl.close()
            self.rapl = None
        if self.nv is not None:
            try:
                self.nv.nvmlShutdown()
            except Exception:
                pass
            self.nv = None
