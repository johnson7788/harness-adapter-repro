实现 /app/cache.py 的 LRU：get/put，容量满时淘汰最久未使用，get 命中要刷新顺序。

只允许修改 `/app/` 下的文件，只用标准库。
自测：`cd /app && python3 /tests/test_solution.py`
