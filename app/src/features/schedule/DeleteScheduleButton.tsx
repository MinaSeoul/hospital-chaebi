import { router } from 'expo-router';
import { useRef, useState } from 'react';
import { Alert } from 'react-native';
import { BottomSheet } from '../../components/Blocks';
import { Button } from '../../components/Button';

export function DeleteScheduleButton({ label, title, when, onDelete }: {
  label: string;
  title: string;
  when: string;
  onDelete: () => Promise<boolean>;
}) {
  const [open, setOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const busy = useRef(false);
  const close = () => { if (!busy.current) setOpen(false); };
  const confirm = async () => {
    if (busy.current) return;
    busy.current = true;
    setDeleting(true);
    try {
      if (await onDelete()) {
        if (router.canGoBack()) router.back();
        else router.replace('/');
      } else {
        Alert.alert('일정을 지우지 못했어요', '알림을 해제하지 못했어요. 다시 시도해 주세요.');
      }
    } finally {
      busy.current = false;
      setDeleting(false);
      setOpen(false);
    }
  };
  return <>
    <Button label={label} icon="delete-outline" variant="link" onPress={() => setOpen(true)} />
    <BottomSheet visible={open} onClose={close} icon="delete-outline" tone="danger" title="이 일정을 지울까요?"
      message={`${title} · ${when}\n\n이 일정과 알림을 지워요. 안내문은 보관함에 남아요. 휴대폰 달력에 넣은 일정은 달력 앱에서 따로 지워 주세요.`}>
      <Button label="지우기" size="large" variant="danger" disabled={deleting} onPress={() => void confirm()} />
      <Button label="그대로 두기" size="large" variant="secondary" disabled={deleting} onPress={close} />
    </BottomSheet>
  </>;
}
