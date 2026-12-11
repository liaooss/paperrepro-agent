"""Conservative adapter for image- and video-centric experiments."""

from __future__ import annotations

from ..models import PaperDoc, RepoScan
from .base import DomainAdapter, ExperimentProfile


class ComputerVisionAdapter(DomainAdapter):
    name = "computer_vision"
    DEFAULT_TASK = "image_classification"

    DOMAIN_CUES = (
        "computer vision",
        "image classification",
        "image recognition",
        "visual recognition",
        "object detection",
        "semantic segmentation",
        "instance segmentation",
        "image segmentation",
        "convolutional neural network",
        "vision transformer",
        "resnet",
        "imagenet",
        "cifar-10",
        "cifar10",
        "coco",
        "cityscapes",
        "ade20k",
        "top-1 accuracy",
        "mean iou",
        "miou",
        "psnr",
        "ssim",
    )
    DEPENDENCY_CUES = (
        "torchvision",
        "opencv",
        "opencv-python",
        "pillow",
        "timm",
        "detectron2",
        "mmcv",
        "kornia",
    )
    PATH_CUES = (
        "vision/",
        "/vision/",
        "cv/",
        "images/",
        "image/",
        "coco/",
        "imagenet/",
        "detection/",
        "segmentation/",
    )
    TASK_RULES = (
        (
            "semantic_segmentation",
            ("semantic segmentation", "image segmentation", "mean iou", "miou", "cityscapes"),
        ),
        ("object_detection", ("object detection", "map@50", "map@75", "coco")),
        (
            "image_classification",
            ("image classification", "image recognition", "top-1", "imagenet", "cifar"),
        ),
    )

    def identify(self, doc: PaperDoc, scan: RepoScan) -> ExperimentProfile:
        return self._identify(doc, scan)
