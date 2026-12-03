"""Inference adapter for the pinned VLSP CTC architecture; no remote Python.

Architecture reference: https://huggingface.co/nguyenvulebinh/wav2vec2-base-vi-vlsp2020/blob/main/model_handling.py
Weights are CC-BY-NC-4.0; this adapter is for local evaluation, not redistribution.
"""


def load_local_ctc(folder):
    import torch
    from torch import nn
    from transformers import Wav2Vec2Config,Wav2Vec2Model
    from types import SimpleNamespace

    class LocalCTC(nn.Module):
        def __init__(self,config):
            super().__init__();self.config=config
            self.wav2vec2=Wav2Vec2Model(config)
            self.feature_transform=nn.Sequential()
            for i in range(1,4):
                for prefix,layer in [('linear',nn.Linear(config.hidden_size,config.hidden_size)),
                                     ('bn',nn.BatchNorm1d(config.hidden_size)),
                                     ('activation',nn.LeakyReLU()),('drop',nn.Dropout(config.final_dropout))]:
                    self.feature_transform.add_module(f'{prefix}{i}',layer)
            self.lm_head=nn.Linear(config.hidden_size,config.vocab_size)

        def forward(self,values):
            hidden=self.wav2vec2(values).last_hidden_state
            shape=hidden.shape
            transformed=self.feature_transform(hidden.reshape(-1,shape[-1])).reshape(shape)
            return SimpleNamespace(logits=self.lm_head(transformed))

    config=Wav2Vec2Config.from_pretrained(folder,local_files_only=True)
    model=LocalCTC(config)
    state=torch.load(folder/'pytorch_model.bin',map_location='cpu',weights_only=True)
    # Torch moved weight_norm tensors to parametrizations; retain both exact tensors.
    prefix='wav2vec2.encoder.pos_conv_embed.conv.'
    expected=model.state_dict()
    for old,new in [('weight_g','parametrizations.weight.original0'),('weight_v','parametrizations.weight.original1')]:
        if prefix+old in state and prefix+new in expected:
            state[prefix+new]=state.pop(prefix+old)
    model.load_state_dict(state,strict=True)
    return model.eval()
