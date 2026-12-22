// CodeInput (sign-in boards): typing moves on, a paste fills every box, Backspace goes back,
// and a full code is announced once.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { nextTick, ref } from 'vue'
import CodeInput from '@/components/ui/CodeInput.vue'

function mountInput(start = ''): { input: ReturnType<typeof mount>; code: ReturnType<typeof ref<string>> } {
  const code = ref(start)
  const input = mount(CodeInput, {
    props: {
      modelValue: code.value,
      length: 6,
      label: 'Code',
      'onUpdate:modelValue': async (value: string) => {
        code.value = value
        await input.setProps({ modelValue: value })
      },
    },
    attachTo: document.body,
  })
  return { input, code }
}

describe('a code input', () => {
  it('has one box per digit, the first offering one-time-code autofill', () => {
    const { input } = mountInput()
    const boxes = input.findAll('input')
    expect(boxes).toHaveLength(6)
    expect(boxes[0]?.attributes('autocomplete')).toBe('one-time-code')
    expect(boxes[1]?.attributes('autocomplete')).toBe('off')
    input.unmount()
  })

  it('keeps digits only, so a letter never lands in a box', async () => {
    const { input, code } = mountInput()
    await input.findAll('input')[0]?.setValue('a')
    expect(code.value).toBe('')
    input.unmount()
  })

  it('fills every box from a paste, even with spaces in it', async () => {
    const { input, code } = mountInput()
    await input.findAll('input')[2]?.trigger('paste', { clipboardData: { getData: () => '482 931' } })
    expect(code.value).toBe('482931')
    expect(input.emitted('complete')).toEqual([['482931']])
    input.unmount()
  })

  it('moves back and clears the digit before with Backspace on an empty box', async () => {
    const { input, code } = mountInput('48')
    await input.findAll('input')[2]?.trigger('keydown', { key: 'Backspace' })
    await nextTick()
    expect(code.value).toBe('4')
    expect(document.activeElement).toBe(input.findAll('input')[1]?.element)
    input.unmount()
  })

  it('takes a digit typed into a filled box, as fast typing or autofill does', async () => {
    const { input, code } = mountInput('1')
    await input.findAll('input')[0]?.setValue('12')
    expect(code.value).toBe('2')
    expect(document.activeElement).toBe(input.findAll('input')[1]?.element)
    input.unmount()
  })

  it('puts a digit typed past the first empty box into that box', async () => {
    const { input, code } = mountInput('4')
    await input.findAll('input')[4]?.setValue('8')
    expect(code.value).toBe('48')
    expect(document.activeElement).toBe(input.findAll('input')[2]?.element)
    input.unmount()
  })
})
