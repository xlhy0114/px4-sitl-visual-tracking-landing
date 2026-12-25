from setuptools import setup

package_name = "uav_visual_landing"

setup(
    name=package_name,
    version="1.0.0",
    packages=[package_name],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="XTU AI 2023-1 Team",
    maintainer_email="xlhy_uav@local",
    description="Dual-mode visual target tracking and PX4 Offboard autonomous landing.",
    license="MIT",
    entry_points={
        "console_scripts": [
            "perception_node = uav_visual_landing.perception_node:main",
            "offboard_landing_node = uav_visual_landing.offboard_landing_node:main",
        ],
    },
)
