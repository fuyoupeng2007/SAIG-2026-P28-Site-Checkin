# 第 28 题 · 施工进度和现场验收打卡

蜂鸟打卡网页演示版。主管发布点位任务，现场人员按点位提交照片，主管核对回执、标记整改并复核。照片仅供项目内部使用，使用自制样例体验。

在仓库根目录使用 Python 3.12 或更新版本。

    python -m pip install pillow qrcode pypdf pypdfium2 numpy opencv-python onnxruntime
    python workshop/mobile/server.py

在同一电脑用两个 Chrome 窗口打开 [主管调度台](http://127.0.0.1:18228/tasks) 和 [打卡端](http://127.0.0.1:18228/28)，打卡端可切换手机视口。默认仅监听本机。工作数据与随机连接凭据存放在 workshop/mobile/private，勿上传。

web/field.html 是打卡端运行版本。workshop/mobile 包含服务端、调度界面和移动端相关源码。录屏展示手机网页与主管网页。独立包不含签名安装包、运行记录、现场照片、其他赛题服务或额外物料计数模型，安卓安装和扩展计数不在本次网页演示范围内。
