"""Step 2 of training: teach a small neural network to tell fresh from rotten.

    python -I training/train.py ~/datasets/fresh_rotten/prepared

Transfer learning
-----------------
We do not start from zero. MobileNetV3 is a small network that already knows
how to see: it was trained on 1.2 million everyday photos (ImageNet). We
replace its last layer, which chose among 1,000 objects, with a new one that
has two answers (fresh, rotten), and train everything a little more on our
photos. A laptop GPU does it in a few minutes.

Augmentation
------------
Each time a photo is shown to the network it is changed at random: cropped,
flipped, rotated, brighter or darker. The network never sees exactly the same
picture twice, so it has to learn what rot looks like, not memorise photos.

The result is backend/src/freshness.onnx. ONNX is a file format for trained
networks; the Lambda function runs it with the small "onnxruntime" library,
so PyTorch is only needed here, on the training machine.
"""

import sys
from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms

MODEL_FILE = Path(__file__).resolve().parent.parent / "backend" / "src" / "freshness.onnx"
SIZE = 224            # the network looks at 224 x 224 pixels
EPOCHS = 8            # how many times it goes through all the training photos
BATCH = 64            # photos per step
LEARNING_RATE = 3e-4
MEAN, STD = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]   # what MobileNet expects (ImageNet)

AUGMENT = transforms.Compose([
    transforms.RandomResizedCrop(SIZE, scale=(0.5, 1.0)),
    transforms.RandomHorizontalFlip(),
    transforms.RandomVerticalFlip(),
    transforms.RandomRotation(20, fill=255),
    transforms.ColorJitter(brightness=0.3, contrast=0.3, saturation=0.2),
    transforms.ToTensor(),
])
PLAIN = transforms.Compose([transforms.Resize((SIZE, SIZE)), transforms.ToTensor()])


class ForTheApp(nn.Module):
    """What the app runs: pixels in (0 to 255), probability of "rotten" out (0 to 1)."""

    def __init__(self, network):
        super().__init__()
        self.network = network
        self.register_buffer("mean", torch.tensor(MEAN).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor(STD).view(1, 3, 1, 1))

    def forward(self, pixels):
        scores = self.network((pixels / 255 - self.mean) / self.std)
        return scores.softmax(dim=1)[:, 1]          # class 0 = fresh, class 1 = rotten


def accuracy(network, photos, device):
    """Share of validation photos the network gets right, and its two kinds of mistakes."""
    network.eval()
    right = missed_rotten = false_alarms = total = 0
    with torch.no_grad():
        for pixels, truth in photos:
            guess = network(pixels.to(device) * 255) > 0.5
            truth = truth.to(device).bool()
            right += (guess == truth).sum().item()
            missed_rotten += (truth & ~guess).sum().item()
            false_alarms += (~truth & guess).sum().item()
            total += len(truth)
    return right / total, missed_rotten, false_alarms


def main(folder):
    folder = Path(folder).expanduser()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    torch.manual_seed(0)

    training = datasets.ImageFolder(folder / "train", AUGMENT)       # classes: fresh=0, rotten=1
    validation = datasets.ImageFolder(folder / "val", PLAIN)
    training_photos = DataLoader(training, BATCH, shuffle=True, num_workers=8, drop_last=True)
    validation_photos = DataLoader(validation, BATCH, num_workers=8)
    print(f"{len(training)} training photos, {len(validation)} validation photos, on {device}")

    network = models.mobilenet_v3_large(weights="IMAGENET1K_V2")
    network.classifier[3] = nn.Linear(network.classifier[3].in_features, 2)   # the new last layer
    network = ForTheApp(network).to(device)

    # Label smoothing: do not push the network to be 100 % sure. Its doubt is
    # useful to us, because the fuzzy system works with degrees, not yes/no.
    loss_function = nn.CrossEntropyLoss(label_smoothing=0.1)
    optimizer = torch.optim.AdamW(network.parameters(), lr=LEARNING_RATE, weight_decay=0.01)
    schedule = torch.optim.lr_scheduler.OneCycleLR(
        optimizer, max_lr=LEARNING_RATE, total_steps=EPOCHS * len(training_photos))

    best = 0
    for epoch in range(1, EPOCHS + 1):
        network.train()
        total_loss = 0
        for pixels, truth in training_photos:
            pixels, truth = pixels.to(device), truth.to(device)
            scores = network.network((pixels - network.mean) / network.std)
            loss = loss_function(scores, truth)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            schedule.step()
            total_loss += loss.item()

        share, missed_rotten, false_alarms = accuracy(network, validation_photos, device)
        print(f"epoch {epoch}: loss {total_loss / len(training_photos):.3f}   validation {share:.1%} right, "
              f"{missed_rotten} rotten missed, {false_alarms} false alarms")
        if share > best:                                # keep the best version, not the last one
            best = share
            save(network)
    print(f"saved {MODEL_FILE.name} ({MODEL_FILE.stat().st_size / 1e6:.1f} MB), validation {best:.1%}")


def save(network):
    network.eval()
    example = torch.zeros(1, 3, SIZE, SIZE, device=next(network.parameters()).device)
    torch.onnx.export(network, example, str(MODEL_FILE), input_names=["pixels"], output_names=["rotten"],
                      dynamo=False)


if __name__ == "__main__":
    main(sys.argv[1])
